import logging

from include.repository_intelligence.documentation_client import (
    DocumentationClient,
)
from include.repository_intelligence.documentation_database import (
    DocumentationDatabase,
)

logger = logging.getLogger(__name__)


class DocumentationSynchronizer:
    """Coordinate versioned documentation acquisition and persistence."""

    def __init__(self, conn_id="repository_intelligence_db"):
        self.db = DocumentationDatabase(conn_id=conn_id)

    def synchronize_version(
        self,
        version,
        package=DocumentationClient.CORE_PACKAGE,
    ):
        """Acquire and persist a complete documentation version."""

        with DocumentationClient() as client:

            # Resolve the stable alias before acquisition.
            if version == "stable":
                version = client.get_stable_version(package=package)

            # Retrieve the expected documentation manifest.
            manifest = client.get_manifest(
                version,
                package=package,
            )

            base_url = f"{client.BASE_URL}/{package}/{version}"

            # Register the explicit documentation version.
            version_id = self.db.register_version(
                package=package,
                version=version,
                base_url=base_url,
            )

            # Hold exclusive ownership throughout the acquisition.
            with self.db.acquisition_lock(version_id) as connection:

                # Recover abandoned acquisitions before starting a new run.
                recovered_runs = self.db.recover_abandoned_runs(
                    connection,
                    version_id,
                )

                # Initialize acquisition and register expected pages.
                run_id = self.db.start_acquisition(
                    version_id,
                    manifest,
                    includes_openapi=True,
                    connection=connection,
                )

                total = len(manifest)

                logger.info(
                    "Documentation synchronization started: "
                    "package=%s version=%s run_id=%s documents=%s",
                    package,
                    version,
                    run_id,
                    total,
                )

                try:
                    for position, entry in enumerate(manifest, start=1):

                        logger.info(
                            "Synchronizing document %s/%s: "
                            "package=%s version=%s path=%s",
                            position,
                            total,
                            package,
                            version,
                            entry["document_path"],
                        )

                        document = client.get_document(entry)

                        self.db.store_document(
                            version_id,
                            run_id,
                            document,
                            connection=connection,
                        )

                    # Verify complete manifest coverage.
                    summary = self.db.complete_acquisition(
                        run_id,
                        connection=connection,
                    )

                except Exception as error:

                    logger.exception(
                        "Documentation synchronization failed: "
                        "package=%s version=%s run_id=%s",
                        package,
                        version,
                        run_id,
                    )

                    try:
                        self.db.fail_acquisition(
                            run_id,
                            error,
                            connection=connection,
                        )

                    except Exception:
                        logger.exception(
                            "Unable to record acquisition failure: "
                            "run_id=%s",
                            run_id,
                        )

                    raise

        result = {
            "package": package,
            "version": version,
            "run_id": run_id,
            "recovered_runs": recovered_runs,
            **summary,
        }

        logger.info(
            "Documentation synchronization completed: %s",
            result,
        )

        return result