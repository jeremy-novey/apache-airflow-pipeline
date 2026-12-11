"""Transactional storage for retrieval outputs. Extraction happens outside this module."""

from contextlib import closing, contextmanager
from hashlib import sha256
import json

from psycopg2.extras import Json


ACQUISITION_LOCK = 741001
ATTEMPT_LOCK = 741002
GENERATION_LOCK = 741003
SOURCES = {"html": "html_revision_id", "openapi": "openapi_revision_id"}
OUTPUT_ROWS = {
    "unit": ("unit_key", "kind", "parent_id", "ordinal", "title", "locator",
             "anchor", "aliases", "searchable", "subject_release", "subject_date", "metadata"),
    "block": ("owner_id", "ordinal", "kind", "locator", "local_text", "display_payload", "provenance"),
    "shared_body": ("symbol_id", "block_id"),
    "literal": ("unit_id", "block_id", "locator", "literal_text"),
    "chunk": ("unit_id", "ordinal", "indexed_text", "local_length"),
    "chunk_slice": ("chunk_id", "ordinal", "block_id", "attribution", "start_char", "end_char"),
    "identifier": ("unit_id", "block_id", "kind", "context_key", "value", "ordinal", "attribution", "locator"),
    "coverage": ("locator", "diagnostic_key", "outcome", "substantive", "recovered_content", "detail"),
}
ROW_REFERENCES = {
    "parent_id": "unit", "owner_id": "unit", "unit_id": "unit", "symbol_id": "unit",
    "block_id": "block", "chunk_id": "chunk",
}
JSON_FIELDS = {"metadata", "display_payload", "provenance", "recovered_content", "detail"}
KEYED_ROWS = {"unit", "block", "chunk"}
PROFILE_JSON_FIELDS = {
    "extraction_profile": {"config"}, "search_profile": {"settings"},
}
HTML_AUDIT_FIELDS = {
    "unit_distribution", "chunk_distribution", "unsupported", "failures",
    "anchor_diagnostics", "oversized", "exclusions", "zero_chunk_documents",
    "duplicate_ownership", "unexplained_candidates",
}


def digest_json(value):
    """Hash the canonical, versioned JSON representation used by storage."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return sha256(encoded.encode("utf-8")).hexdigest()


def extraction_implementation_digest(files):
    """Hash a caller-owned manifest of stable relative paths to implementation bytes."""
    if not files:
        raise ValueError("An explicit extraction implementation manifest is required")
    return digest_json({path: sha256(content).hexdigest() for path, content in files.items()})


class RetrievalDatabase:
    """Use a DB-API connection factory, such as PostgresHook.get_conn."""

    def __init__(self, connect):
        self.connect = connect

    @contextmanager
    def transaction(self):
        with closing(self.connect()) as connection:
            connection.set_session(isolation_level="READ COMMITTED", autocommit=False)
            with connection, connection.cursor() as cursor:
                yield cursor

    def register_extraction_profile(self, kind, algorithm_version, parser, parser_version, config, files):
        values = {
            "kind": kind, "algorithm_version": algorithm_version, "parser": parser,
            "parser_version": parser_version, "config": config,
            "implementation_digest": extraction_implementation_digest(files),
        }
        return self._register_profile("extraction_profile", values)

    def register_search_profile(self, text_config, settings):
        return self._register_profile("search_profile", {"text_config": text_config, "settings": settings})

    def _register_profile(self, table, values):
        fingerprint = digest_json(values)
        columns = ", ".join(values)
        params = [Json(value) if key in PROFILE_JSON_FIELDS[table] else value for key, value in values.items()]
        placeholders = ", ".join(["%s"] * (len(params) + 1))
        with self.transaction() as cursor:
            cursor.execute(
                f"""INSERT INTO retrieval_{table} (fingerprint, {columns}) VALUES ({placeholders})
                    ON CONFLICT (fingerprint) DO NOTHING""",
                [fingerprint, *params],
            )
            cursor.execute(f"SELECT id FROM retrieval_{table} WHERE fingerprint = %s", (fingerprint,))
            return cursor.fetchone()[0]

    @contextmanager
    def _worker(self, table, namespace, values):
        """Expose the worker row only after its session has acquired ownership."""
        columns = ", ".join(values)
        placeholders = ", ".join(["%s"] * len(values))
        with closing(self.connect()) as connection:
            connection.set_session(isolation_level="READ COMMITTED", autocommit=False)
            with connection, connection.cursor() as cursor:
                cursor.execute(
                    f"INSERT INTO retrieval_{table} ({columns}) VALUES ({placeholders}) RETURNING id",
                    list(values.values()),
                )
                job_id = cursor.fetchone()[0]
                cursor.execute("SELECT pg_advisory_lock(%s, %s)", (namespace, job_id))
            try:
                yield connection, job_id
            except Exception as error:
                self._fail_job(connection, table, job_id, str(error))
                raise
            else:
                self._fail_job(connection, table, job_id, "Worker exited before completion")

    @staticmethod
    def _fail_job(connection, table, job_id, reason):
        if connection.closed:
            return
        unfinished = "running" if table == "extraction_attempt" else "building"
        evidence = ", error_detail = %s" if table == "extraction_attempt" else ", validation_detail = %s"
        detail = reason if table == "extraction_attempt" else Json({"failure": reason})
        with connection, connection.cursor() as cursor:
            cursor.execute(
                f"""UPDATE retrieval_{table} SET status = 'failed', finished_at = clock_timestamp(){evidence}
                    WHERE id = %s AND status = %s""",
                (detail, job_id, unfinished),
            )

    def recover_interrupted(self, kind, job_id):
        """Fail an unfinished row only after proving its worker no longer holds ownership."""
        table, namespace, status = {
            "extraction": ("extraction_attempt", ATTEMPT_LOCK, "running"),
            "generation": ("generation", GENERATION_LOCK, "building"),
        }[kind]
        with self.transaction() as cursor:
            cursor.execute("SELECT pg_try_advisory_xact_lock(%s, %s)", (namespace, job_id))
            if not cursor.fetchone()[0]:
                return False
            evidence = ("error_detail = 'Worker ownership was released'" if kind == "extraction"
                        else """validation_detail = '{"failure":"Worker ownership was released"}'::jsonb""")
            cursor.execute(
                f"""UPDATE retrieval_{table} SET status = 'failed', finished_at = clock_timestamp(), {evidence}
                    WHERE id = %s AND status = %s""",
                (job_id, status),
            )
            return cursor.rowcount == 1

    def extraction_worker(self, profile_id, kind, revision_id, git_commit, implementation_dirty):
        return self._worker("extraction_attempt", ATTEMPT_LOCK, {
            "profile_id": profile_id, "kind": kind, SOURCES[kind]: revision_id,
            "git_commit": git_commit, "implementation_dirty": implementation_dirty,
        })

    def find_extraction(self, profile_id, kind, revision_id):
        with self.transaction() as cursor:
            cursor.execute(
                f"""SELECT id FROM retrieval_extraction
                    WHERE profile_id = %s AND {SOURCES[kind]} = %s AND sealed_at IS NOT NULL""",
                (profile_id, revision_id),
            )
            row = cursor.fetchone()
            return row[0] if row else None

    def complete_extraction(self, worker, output):
        """Write a complete bundle. Row references use caller-supplied local keys."""
        connection, attempt_id = worker
        unknown = set(output) - OUTPUT_ROWS.keys()
        if unknown or not output.get("coverage"):
            raise ValueError(f"Invalid output groups or missing coverage: {sorted(unknown)}")
        if any(not isinstance(rows, list) for rows in output.values()):
            raise ValueError("Output groups must be ordered lists")
        evidence = {kind: output.get(kind, []) for kind in OUTPUT_ROWS}
        output_digest = digest_json(evidence)
        with connection, connection.cursor() as cursor:
            cursor.execute(
                """SELECT profile_id, kind, html_revision_id, openapi_revision_id
                   FROM retrieval_extraction_attempt WHERE id = %s AND status = 'running' FOR UPDATE""",
                (attempt_id,),
            )
            profile, kind, html, openapi = cursor.fetchone()
            revision = html if kind == "html" else openapi
            cursor.execute(
                """INSERT INTO retrieval_extraction
                   (attempt_id, profile_id, html_revision_id, openapi_revision_id, output_digest)
                   VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id""",
                (attempt_id, profile, html, openapi, output_digest),
            )
            inserted = cursor.fetchone()
            if inserted is None:
                cursor.execute(
                    f"""SELECT id, output_digest FROM retrieval_extraction
                        WHERE profile_id = %s AND {SOURCES[kind]} = %s AND sealed_at IS NOT NULL""",
                    (profile, revision),
                )
                existing = cursor.fetchone()
                if existing is None or existing[1] != output_digest:
                    raise ValueError("Competing extraction output differs or is incomplete")
                cursor.execute(
                    """UPDATE retrieval_extraction_attempt SET status = 'reused',
                       finished_at = clock_timestamp(), error_detail = 'Identical completed output reused'
                       WHERE id = %s""",
                    (attempt_id,),
                )
                return existing[0]
            extraction_id = inserted[0]
            self._write_output(cursor, extraction_id, evidence)
            cursor.execute(
                "UPDATE retrieval_extraction SET sealed_at = clock_timestamp() WHERE id = %s", (extraction_id,)
            )
            cursor.execute(
                """UPDATE retrieval_extraction_attempt SET status = 'completed',
                   finished_at = clock_timestamp() WHERE id = %s""",
                (attempt_id,),
            )
            return extraction_id

    @staticmethod
    def _write_output(cursor, extraction_id, output):
        ids = {group: {} for group in KEYED_ROWS}
        for group, allowed in OUTPUT_ROWS.items():
            for entry in output[group]:
                row = dict(entry)
                key = row.pop("key") if group in KEYED_ROWS else None
                if set(row) - set(allowed) or (group in KEYED_ROWS and key in ids[group]):
                    raise ValueError(f"Unexpected fields or duplicate local key in {group}")
                if group == "coverage":
                    row["evidence_digest"] = digest_json(row)
                for column, target in ROW_REFERENCES.items():
                    if row.get(column) is not None:
                        row[column] = ids[target][row[column]]
                columns = ", ".join(["extraction_id", *row])
                placeholders = ", ".join(["%s"] * (len(row) + 1))
                returning = " RETURNING id" if group in KEYED_ROWS else ""
                params = [Json(value) if name in JSON_FIELDS else value for name, value in row.items()]
                cursor.execute(
                    f"INSERT INTO retrieval_{group} ({columns}) VALUES ({placeholders}){returning}",
                    [extraction_id, *params],
                )
                if group in KEYED_ROWS:
                    ids[group][key] = cursor.fetchone()[0]

    def approve_exception(self, coverage_id, evidence_digest, reviewer, reason):
        with self.transaction() as cursor:
            cursor.execute(
                """INSERT INTO retrieval_coverage_exception (coverage_id, evidence_digest, reviewer, reason)
                   VALUES (%s, %s, %s, %s) RETURNING id""",
                (coverage_id, evidence_digest, reviewer, reason),
            )
            return cursor.fetchone()[0]

    def generation_worker(self, version_id, acquisition_id, html_profile_id, openapi_profile_id):
        return self._worker("generation", GENERATION_LOCK, {
            "version_id": version_id, "acquisition_id": acquisition_id,
            "html_profile_id": html_profile_id, "openapi_profile_id": openapi_profile_id,
        })

    def generation_coverage(self, generation_id):
        with self.transaction() as cursor:
            cursor.execute(
                """SELECT kind, revision_id, extraction_id, included FROM retrieval_generation_coverage
                   WHERE generation_id = %s ORDER BY kind, revision_id""",
                (generation_id,),
            )
            return cursor.fetchall()

    def validate_generation(self, worker, *, html_audit, exception_ids=()):
        connection, generation_id = worker
        approvals = sorted(set(exception_ids))
        if not HTML_AUDIT_FIELDS <= html_audit.keys():
            raise ValueError("A whole-snapshot HTML audit is required")
        if html_audit["duplicate_ownership"] != 0 or html_audit["unexplained_candidates"] != 0:
            raise ValueError("HTML audit has unresolved ownership or coverage failures")
        with connection, connection.cursor() as cursor:
            cursor.execute(
                """SELECT acquisition_id, html_profile_id, openapi_profile_id FROM retrieval_generation
                   WHERE id = %s AND status = 'building' FOR UPDATE""",
                (generation_id,),
            )
            inputs = cursor.fetchone()
            if inputs is None:
                raise ValueError("Generation is not building")
            cursor.execute(
                """INSERT INTO retrieval_generation_member (generation_id, extraction_id)
                   SELECT generation_id, extraction_id FROM retrieval_generation_coverage
                   WHERE generation_id = %s AND extraction_id IS NOT NULL ON CONFLICT DO NOTHING""",
                (generation_id,),
            )
            cursor.execute(
                """SELECT x.id FROM retrieval_coverage_exception x
                   JOIN retrieval_coverage c ON c.id = x.coverage_id
                   JOIN retrieval_generation_member m ON m.extraction_id = c.extraction_id
                   WHERE m.generation_id = %s AND x.id = ANY(%s::bigint[]) ORDER BY x.id""",
                (generation_id, approvals),
            )
            if [row[0] for row in cursor.fetchall()] != approvals:
                raise ValueError("Approval does not belong to the generation")
            cursor.execute(
                """SELECT e.id, e.output_digest FROM retrieval_generation_member m
                   JOIN retrieval_extraction e ON e.id = m.extraction_id
                   WHERE m.generation_id = %s ORDER BY e.id""",
                (generation_id,),
            )
            outputs = cursor.fetchall()
            cursor.execute(
                """SELECT count(*), count(*) FILTER (WHERE NOT EXISTS (
                       SELECT 1 FROM retrieval_chunk c WHERE c.extraction_id = e.id
                   ))
                   FROM retrieval_generation_member m
                   JOIN retrieval_extraction e ON e.id = m.extraction_id
                   WHERE m.generation_id = %s AND e.html_revision_id IS NOT NULL""",
                (generation_id,),
            )
            sources, zero_chunk_sources = cursor.fetchone()
            manifest = {
                "inputs": inputs, "outputs": outputs, "exception_ids": approvals,
                "html_audit": html_audit,
                "stored_html_counts": {"sources": sources, "zero_chunk_sources": zero_chunk_sources},
            }
            cursor.execute(
                """UPDATE retrieval_generation SET status = 'validated', finished_at = clock_timestamp(),
                   manifest_digest = %s, validation_detail = %s WHERE id = %s""",
                (digest_json(manifest), Json(manifest), generation_id),
            )

    def publish(self, version_id, candidate_id, expected_active_id):
        """Return published, busy, or stale. Lock before querying the latest snapshot."""
        with self.transaction() as cursor:
            cursor.execute("SELECT pg_try_advisory_xact_lock(%s, %s)", (ACQUISITION_LOCK, version_id))
            if not cursor.fetchone()[0]:
                return "busy"
            cursor.execute(
                """SELECT current.acquisition_id, active.generation_id, g.acquisition_id, g.status
                   FROM retrieval_current_publication current
                   LEFT JOIN retrieval_publication active USING (version_id)
                   JOIN retrieval_generation g ON g.version_id = current.version_id AND g.id = %s
                   WHERE current.version_id = %s""",
                (candidate_id, version_id),
            )
            state = cursor.fetchone()
            if state is None:
                return "stale"
            latest, active, acquisition, status = state
            if latest != acquisition or status != "validated":
                return "stale"
            if active == candidate_id:
                return "published"
            if active != expected_active_id:
                return "stale"
            cursor.execute(
                """INSERT INTO retrieval_publication (version_id, generation_id, published_at)
                   VALUES (%s, %s, clock_timestamp())
                   ON CONFLICT (version_id) DO UPDATE
                   SET generation_id = EXCLUDED.generation_id, published_at = EXCLUDED.published_at
                   WHERE retrieval_publication.generation_id IS NOT DISTINCT FROM %s
                   RETURNING published_at""",
                (version_id, candidate_id, expected_active_id),
            )
            result = cursor.fetchone()
            if result is None:
                return "stale"
            cursor.execute(
                """UPDATE retrieval_generation SET first_published_at = %s
                   WHERE id = %s AND first_published_at IS NULL""",
                (result[0], candidate_id),
            )
            return "published"

    def current_publication(self, package, version):
        with self.transaction() as cursor:
            cursor.execute(
                """SELECT acquisition_id, generation_id FROM retrieval_current_publication
                   WHERE package = %s AND version = %s""",
                (package, version),
            )
            return cursor.fetchone()

    def citations(self, generation_id, chunk_id):
        """Return observed URLs only. Legacy associations may have unknown URLs."""
        with self.transaction() as cursor:
            cursor.execute(
                """SELECT g.acquisition_id, i.document_path, i.observed_url, r.url,
                          u.anchor, u.aliases, u.locator
                   FROM retrieval_generation g
                   JOIN retrieval_generation_member m ON m.generation_id = g.id
                   JOIN retrieval_extraction e ON e.id = m.extraction_id
                   JOIN retrieval_chunk c ON c.extraction_id = e.id
                   JOIN retrieval_unit u ON u.id = c.unit_id
                   LEFT JOIN documentation_openapi_revisions o ON o.id = e.openapi_revision_id
                   LEFT JOIN documentation_openapi_resources r ON r.id = o.resource_id
                   LEFT JOIN documentation_openapi_observations observation
                     ON observation.acquisition_run_id = g.acquisition_id AND observation.revision_id = o.id
                   JOIN documentation_acquisition_items i ON i.acquisition_run_id = g.acquisition_id
                     AND (i.revision_id = e.html_revision_id OR i.document_path = observation.document_path)
                   WHERE g.id = %s AND c.id = %s AND g.first_published_at IS NOT NULL
                   ORDER BY i.document_path COLLATE "C" """,
                (generation_id, chunk_id),
            )
            return cursor.fetchall()

    def exact_occurrences(self, generation_id, kind, value, context_key=""):
        with self.transaction() as cursor:
            cursor.execute(
                """SELECT i.unit_id, i.block_id, i.attribution, i.locator
                   FROM retrieval_generation_member m
                   JOIN retrieval_generation g ON g.id = m.generation_id
                   JOIN retrieval_identifier i ON i.extraction_id = m.extraction_id
                   WHERE g.id = %s AND g.first_published_at IS NOT NULL
                     AND md5(i.value) = md5(%s) AND i.value = %s
                     AND i.kind = %s AND i.context_key = %s
                   ORDER BY i.unit_id, i.ordinal""",
                (generation_id, value, value, kind, context_key),
            )
            return cursor.fetchall()

    def record_evaluation(self, generation_id, search_profile_id, dataset_version, judgment_version,
                          split, runtime_metadata, queries):
        with self.transaction() as cursor:
            cursor.execute(
                """INSERT INTO retrieval_evaluation
                   (generation_id, search_profile_id, dataset_version, judgment_version, split, runtime_metadata)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
                (generation_id, search_profile_id, dataset_version, judgment_version, split, Json(runtime_metadata)),
            )
            evaluation_id = cursor.fetchone()[0]
            for query_key, query_input, hits in queries:
                cursor.execute(
                    "INSERT INTO retrieval_evaluation_query VALUES (%s, %s, %s)",
                    (evaluation_id, query_key, Json(query_input)),
                )
                for rank, (chunk_id, score) in enumerate(hits, 1):
                    cursor.execute(
                        "INSERT INTO retrieval_evaluation_hit VALUES (%s, %s, %s, %s, %s)",
                        (evaluation_id, query_key, rank, chunk_id, score),
                    )
            return evaluation_id
