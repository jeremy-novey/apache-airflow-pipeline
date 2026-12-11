import logging
from contextlib import closing, contextmanager

from airflow.providers.postgres.hooks.postgres import PostgresHook

logger = logging.getLogger(__name__)


class DocumentationDatabase:
    """Manage Airflow documentation storage operations."""


    @contextmanager
    def acquisition_lock(self, version_id):
        """Hold an exclusive session-level lock for a documentation version."""

        lock_namespace = 741001

        with closing(self.hook.get_conn()) as connection:
            connection.autocommit = False

            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_try_advisory_lock(%s, %s);",
                    (lock_namespace, version_id),
                )

                acquired = cursor.fetchone()[0]

            if not acquired:
                raise RuntimeError(
                    "Documentation acquisition is already active: "
                    f"version_id={version_id}"
                )

            logger.info(
                "Documentation acquisition lock acquired: version_id=%s",
                version_id,
            )

            connection.commit()
            # Closing the session releases its advisory locks, even on failure.
            yield connection

    def recover_abandoned_runs(self, connection, version_id):
        """Finalize abandoned runs while holding the acquisition lock."""

        sql = """
            UPDATE documentation_acquisition_runs
            SET status = 'failed',
                completed_at = NOW(),
                error_message = %s
            WHERE version_id = %s
              AND status = 'running'
            RETURNING id, processed_documents;
        """

        reason = (
            "Automatic recovery: previous acquisition "
            "no longer holds the version advisory lock"
        )

        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, (reason, version_id))
                recovered = cursor.fetchall()
            connection.commit()
        except Exception:
            connection.rollback()
            raise

        for run_id, processed_documents in recovered:
            logger.warning(
                "Abandoned acquisition automatically recovered: "
                "version_id=%s run_id=%s processed_documents=%s",
                version_id,
                run_id,
                processed_documents,
            )

        return [
            {
                "run_id": run_id,
                "processed_documents": processed_documents,
            }
            for run_id, processed_documents in recovered
        ]

    def recover_abandoned_acquisition(
        self,
        run_id,
        reason,
        *,
        confirmed_abandoned=False,
    ):
        """Mark a confirmed abandoned acquisition as failed."""

        if confirmed_abandoned is not True:
            raise ValueError(
                "Recovery requires explicit confirmation that "
                "the acquisition is no longer executing"
            )

        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(
                "An acquisition recovery reason is required"
            )

        with closing(self.hook.get_conn()) as lookup:
            with lookup.cursor() as cursor:
                cursor.execute(
                    "SELECT version_id FROM documentation_acquisition_runs WHERE id = %s",
                    (run_id,),
                )
                row = cursor.fetchone()
        if row is None:
            raise ValueError(f"Acquisition {run_id} does not exist")

        with self.acquisition_lock(row[0]) as connection:
            processed_documents = self.fail_acquisition(
                run_id,
                f"Manual recovery: {reason.strip()}",
                connection=connection,
            )

        logger.warning(
            "Abandoned acquisition recovered: "
            "run_id=%s processed_documents=%s",
            run_id,
            processed_documents,
        )

        return {
            "run_id": run_id,
            "status": "failed",
            "processed_documents": processed_documents,
            "recovered": True,
        }

    def __init__(
        self,
        conn_id="repository_intelligence_db",
    ):
        self.hook = PostgresHook(
            postgres_conn_id=conn_id
        )

    def register_version(self, package, version, base_url):
        """Insert or update documentation version metadata."""

        sql = """
            INSERT INTO documentation_versions (
                package,
                version,
                base_url
            )
            VALUES (%s, %s, %s)
            ON CONFLICT (package, version) DO UPDATE SET
                base_url = EXCLUDED.base_url,
                last_discovered_at = NOW()
            RETURNING id;
        """

        with closing(self.hook.get_conn()) as connection:
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        sql,
                        (package, version, base_url),
                    )
                    version_id = cursor.fetchone()[0]

                connection.commit()

            except Exception:
                connection.rollback()
                raise

        logger.info(
            "Documentation version registered: "
            "package=%s version=%s id=%s",
            package,
            version,
            version_id,
        )

        return version_id

    def start_acquisition(
        self,
        version_id,
        manifest,
        includes_openapi=False,
        *,
        connection,
    ):
        """Create an acquisition run and register its expected pages."""

        paths = [document["document_path"] for document in manifest]

        if not paths:
            raise ValueError("Documentation manifest is empty")

        if len(paths) != len(set(paths)):
            raise ValueError(
                "Documentation manifest contains duplicate paths"
            )

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO documentation_acquisition_runs (
                        version_id,
                        expected_documents,
                        includes_openapi
                    )
                    VALUES (%s, %s, %s)
                    RETURNING id;
                    """,
                    (
                        version_id,
                        len(paths),
                        includes_openapi,
                    ),
                )

                run_id = cursor.fetchone()[0]

                cursor.executemany(
                    """
                    INSERT INTO documentation_acquisition_items (
                        acquisition_run_id,
                        version_id,
                        document_path
                    )
                    VALUES (%s, %s, %s);
                    """,
                    [
                        (run_id, version_id, path)
                        for path in paths
                    ],
                )

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        logger.info(
            "Documentation acquisition started: "
            "version_id=%s run_id=%s expected=%s "
            "includes_openapi=%s",
            version_id,
            run_id,
            len(paths),
            includes_openapi,
        )

        return run_id
    def _store_openapi(self, cursor, version_id, run_id, document):
        """Store an OpenAPI resource, revision, and observation."""

        specification = document["openapi"]

        if specification is None:
            return None

        # Register the specification resource.
        cursor.execute(
            """
            INSERT INTO documentation_openapi_resources (
                version_id,
                url
            )
            VALUES (%s, %s)
            ON CONFLICT (version_id, url) DO UPDATE SET
                last_seen_at = NOW()
            RETURNING id;
            """,
            (
                version_id,
                specification["url"],
            ),
        )

        resource_id = cursor.fetchone()[0]

        # Identify the latest specification revision.
        cursor.execute(
            """
            SELECT id, content_hash
            FROM documentation_openapi_revisions
            WHERE resource_id = %s
            ORDER BY retrieved_at DESC, id DESC
            LIMIT 1;
            """,
            (resource_id,),
        )

        previous = cursor.fetchone()

        is_new_revision = (
            previous is None
            or previous[1] != specification["content_hash"]
        )

        # Store changed content or reuse the existing revision.
        if is_new_revision:
            cursor.execute(
                """
                INSERT INTO documentation_openapi_revisions (
                    resource_id,
                    version_id,
                    acquisition_run_id,
                    openapi_version,
                    api_version,
                    title,
                    path_count,
                    content_yaml,
                    content_hash,
                    retrieved_at
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s
                )
                RETURNING id;
                """,
                (
                    resource_id,
                    version_id,
                    run_id,
                    specification["openapi_version"],
                    specification["api_version"],
                    specification["title"],
                    specification["path_count"],
                    specification["content_yaml"],
                    specification["content_hash"],
                    specification["retrieved_at"],
                ),
            )

            revision_id = cursor.fetchone()[0]

        else:
            revision_id = previous[0]

        # Associate the specification with its originating page.
        cursor.execute(
            """
            INSERT INTO documentation_openapi_observations (
                acquisition_run_id,
                version_id,
                document_path,
                resource_id,
                revision_id,
                renderer
            )
            VALUES (%s, %s, %s, %s, %s, %s);
            """,
            (
                run_id,
                version_id,
                document["document_path"],
                resource_id,
                revision_id,
                specification["renderer"],
            ),
        )

        logger.info(
            "OpenAPI specification stored: "
            "resource_id=%s revision_id=%s "
            "new_revision=%s path_count=%s",
            resource_id,
            revision_id,
            is_new_revision,
            specification["path_count"],
        )

        return {
            "resource_id": resource_id,
            "revision_id": revision_id,
            "new_revision": is_new_revision,
        }

    def store_document(self, version_id, run_id, document, *, connection):
        """Atomically store a document, revision, and acquisition observation."""

        try:
            with connection.cursor() as cursor:

                # Validate and lock the acquisition run.
                cursor.execute(
                    """
                    SELECT v.package, v.version, r.includes_openapi
                    FROM documentation_acquisition_runs r
                    JOIN documentation_versions v
                        ON v.id = r.version_id
                    WHERE r.id = %s
                      AND r.version_id = %s
                      AND r.status = 'running'
                    FOR UPDATE OF r;
                    """,
                    (run_id, version_id),
                )

                run = cursor.fetchone()

                if run is None:
                    raise ValueError(
                        "Acquisition run is missing or inactive"
                    )

                if run[:2] != (
                    document["package"],
                    document["version"],
                ):
                    raise ValueError(
                        "Document package or version does not "
                        "match acquisition run"
                    )

                includes_openapi = run[2]

                if includes_openapi and "openapi" not in document:
                    raise ValueError(
                        "OpenAPI discovery was not performed: "
                        f"{document['document_path']}"
                    )

                if (
                    not includes_openapi
                    and document.get("openapi") is not None
                ):
                    raise ValueError(
                        "OpenAPI content supplied to an "
                        "HTML-only acquisition run"
                    )

                # Verify that the document belongs to the manifest.
                cursor.execute(
                    """
                    SELECT document_id, revision_id, processed_at
                    FROM documentation_acquisition_items
                    WHERE acquisition_run_id = %s
                      AND version_id = %s
                      AND document_path = %s
                    FOR UPDATE;
                    """,
                    (
                        run_id,
                        version_id,
                        document["document_path"],
                    ),
                )

                item = cursor.fetchone()

                if item is None:
                    raise ValueError(
                        "Document is not in the acquisition manifest: "
                        f"{document['document_path']}"
                    )

                # Prevent duplicate processing within the same run.
                if item[2] is not None:
                    connection.commit()

                    logger.info(
                        "Document already processed: "
                        "run_id=%s path=%s",
                        run_id,
                        document["document_path"],
                    )

                    return {
                        "document_id": item[0],
                        "revision_id": item[1],
                        "new_document": False,
                        "new_revision": False,
                        "already_processed": True,
                    }

                # Register the document if it is new.
                cursor.execute(
                    """
                    INSERT INTO documentation_documents (
                        version_id,
                        document_path,
                        source_filename,
                        title,
                        url,
                        is_generated_api
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (version_id, document_path)
                    DO NOTHING
                    RETURNING id;
                    """,
                    (
                        version_id,
                        document["document_path"],
                        document["source_filename"],
                        document["title"],
                        document["url"],
                        document["is_generated_api"],
                    ),
                )

                result = cursor.fetchone()
                is_new_document = result is not None

                if is_new_document:
                    document_id = result[0]
                else:
                    cursor.execute(
                        """
                        UPDATE documentation_documents
                        SET source_filename = %s,
                            title = %s,
                            url = %s,
                            is_generated_api = %s,
                            last_seen_at = NOW()
                        WHERE version_id = %s
                          AND document_path = %s
                        RETURNING id;
                        """,
                        (
                            document["source_filename"],
                            document["title"],
                            document["url"],
                            document["is_generated_api"],
                            version_id,
                            document["document_path"],
                        ),
                    )

                    document_id = cursor.fetchone()[0]

                # Identify the latest stored content revision.
                cursor.execute(
                    """
                    SELECT id, content_hash
                    FROM documentation_revisions
                    WHERE document_id = %s
                    ORDER BY retrieved_at DESC, id DESC
                    LIMIT 1;
                    """,
                    (document_id,),
                )

                previous = cursor.fetchone()

                is_new_revision = (
                    previous is None
                    or previous[1] != document["content_hash"]
                )

                # Store changed content or reuse the existing revision.
                if is_new_revision:
                    cursor.execute(
                        """
                        INSERT INTO documentation_revisions (
                            document_id,
                            version_id,
                            acquisition_run_id,
                            content_html,
                            content_text,
                            content_hash,
                            retrieved_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        RETURNING id;
                        """,
                        (
                            document_id,
                            version_id,
                            run_id,
                            document["content_html"],
                            document["content_text"],
                            document["content_hash"],
                            document["retrieved_at"],
                        ),
                    )

                    revision_id = cursor.fetchone()[0]

                else:
                    revision_id = previous[0]

                # Record the exact revision observed during this run.
                cursor.execute(
                    """
                    UPDATE documentation_acquisition_items
                    SET document_id = %s,
                        revision_id = %s,
                        processed_at = NOW()
                    WHERE acquisition_run_id = %s
                      AND version_id = %s
                      AND document_path = %s
                      AND processed_at IS NULL
                    RETURNING document_path;
                    """,
                    (
                        document_id,
                        revision_id,
                        run_id,
                        version_id,
                        document["document_path"],
                    ),
                )

                if cursor.fetchone() is None:
                    raise ValueError(
                        "Unable to update acquisition item"
                    )


                # Store associated OpenAPI content.
                if includes_openapi:
                    self._store_openapi(
                        cursor,
                        version_id,
                        run_id,
                        document,
                    )

                # Update acquisition progress.
                cursor.execute(
                    """
                    UPDATE documentation_acquisition_runs
                    SET processed_documents =
                            processed_documents + 1,
                        new_documents =
                            new_documents + %s,
                        new_revisions =
                            new_revisions + %s,
                        unchanged_documents =
                            unchanged_documents + %s
                    WHERE id = %s
                      AND version_id = %s
                      AND status = 'running'
                      AND processed_documents < expected_documents
                    RETURNING id;
                    """,
                    (
                        int(is_new_document),
                        int(is_new_revision),
                        int(not is_new_revision),
                        run_id,
                        version_id,
                    ),
                )

                if cursor.fetchone() is None:
                    raise ValueError(
                        "Unable to update acquisition progress"
                    )

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        logger.info(
            "Documentation stored: path=%s document_id=%s "
            "revision_id=%s new_document=%s new_revision=%s",
            document["document_path"],
            document_id,
            revision_id,
            is_new_document,
            is_new_revision,
        )

        return {
            "document_id": document_id,
            "revision_id": revision_id,
            "new_document": is_new_document,
            "new_revision": is_new_revision,
            "already_processed": False,
        }

    def complete_acquisition(self, run_id, *, connection):
        """Complete an acquisition only when manifest coverage is verified."""

        sql = """
            UPDATE documentation_acquisition_runs AS r
            SET status = 'success',
                completed_at = NOW()
            WHERE r.id = %s
              AND r.status = 'running'
              AND r.processed_documents = r.expected_documents
              AND r.expected_documents = (
                  SELECT COUNT(*)
                  FROM documentation_acquisition_items AS i
                  WHERE i.acquisition_run_id = r.id
              )
              AND NOT EXISTS (
                  SELECT 1
                  FROM documentation_acquisition_items AS i
                  WHERE i.acquisition_run_id = r.id
                    AND i.processed_at IS NULL
              )
            RETURNING
                version_id,
                expected_documents,
                processed_documents,
                new_documents,
                new_revisions,
                unchanged_documents;
        """

        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, (run_id,))
                result = cursor.fetchone()

                if result is None:
                    raise ValueError(
                        "Cannot complete acquisition: "
                        "run is missing, inactive, or has "
                        "incomplete manifest coverage"
                    )

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        logger.info(
            "Documentation acquisition completed: "
            "run_id=%s processed=%s new_revisions=%s "
            "unchanged=%s",
            run_id,
            result[2],
            result[4],
            result[5],
        )

        return {
            "version_id": result[0],
            "expected_documents": result[1],
            "processed_documents": result[2],
            "new_documents": result[3],
            "new_revisions": result[4],
            "unchanged_documents": result[5],
        }

    def fail_acquisition(self, run_id, error, *, connection):
        """Mark an acquisition run as failed."""

        sql = """
            UPDATE documentation_acquisition_runs
            SET status = 'failed',
                completed_at = NOW(),
                error_message = %s
            WHERE id = %s
              AND status = 'running'
            RETURNING processed_documents;
        """

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    sql,
                    (str(error)[:10000], run_id),
                )

                result = cursor.fetchone()

                if result is None:
                    raise ValueError(
                        f"Cannot fail acquisition {run_id}: "
                        "run is missing or inactive"
                    )

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        logger.error(
            "Documentation acquisition failed: "
            "run_id=%s processed=%s error=%s",
            run_id,
            result[0],
            error,
        )

        return result[0]