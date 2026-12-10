
import logging
from datetime import datetime, timedelta, timezone

from include.repository_intelligence.github_client import (
    GitHubClient,
)
from include.repository_intelligence.database import (
    RepositoryDatabase,
)
from include.repository_intelligence.checkpoints import (
    CheckpointManager,
)


logger = logging.getLogger(__name__)


class ResourceSynchronizer:
    """Coordinate repository resource synchronization."""

    RESOURCE_TYPES = (
        "issues",
        "pull_requests",
        "comments",
    )

    DEFAULT_OVERLAP = timedelta(minutes=15)

    def __init__(
        self,
        repository="apache/airflow",
        conn_id="repository_intelligence_db",
    ):
        self.repository = repository
        self.client = GitHubClient(repository)
        self.database = RepositoryDatabase(conn_id)
        self.checkpoints = CheckpointManager(conn_id)

    def initialize_repository(self):
        """Store repository metadata and initialize checkpoints."""

        repository = self.client.get_repository()

        if repository.get("full_name") != self.repository:
            raise ValueError(
                "Unexpected repository returned by GitHub"
            )

        repository_id = self.database.upsert_repository(
            repository
        )

        self.checkpoints.initialize(repository_id)

        logger.info(
            "Repository initialized: %s (ID: %s)",
            self.repository,
            repository_id,
        )

        return repository_id

    def _get_resource_handlers(self, resource_type):
        """Return extraction and storage handlers."""

        handlers = {
            "issues": (
                self.client.iter_issue_pages,
                self.database.upsert_issues,
            ),
            "pull_requests": (
                self.client.iter_pull_request_pages,
                self.database.upsert_pull_requests,
            ),
            "comments": (
                self.client.iter_comment_pages,
                self.database.upsert_comments,
            ),
        }

        if resource_type not in handlers:
            raise ValueError(
                f"Unsupported resource: {resource_type}"
            )

        return handlers[resource_type]

    def _validate_batch(self, resource_type, records):
        """Validate records before database persistence."""

        common_fields = (
            "id",
            "html_url",
            "created_at",
            "updated_at",
        )

        resource_fields = {
            "issues": (
                "number",
                "title",
                "state",
            ),
            "pull_requests": (
                "number",
                "title",
                "state",
            ),
            "comments": (
                "body",
                "issue_url",
            ),
        }

        if resource_type not in resource_fields:
            raise ValueError(
                f"Unsupported resource: {resource_type}"
            )

        if not isinstance(records, list):
            raise ValueError("Expected a list of records")

        required_fields = (
            common_fields + resource_fields[resource_type]
        )

        for record in records:

            if not isinstance(record, dict):
                raise ValueError(
                    "Expected a dictionary record"
                )

            missing = [
                field
                for field in required_fields
                if field not in record
                or record[field] is None
            ]

            if missing:
                raise ValueError(
                    f"Invalid {resource_type} record "
                    f"{record.get('id')}: "
                    f"missing fields {missing}"
                )

            if (
                resource_type == "issues"
                and "pull_request" in record
            ):
                raise ValueError(
                    "Pull request found in issue batch"
                )

            for field in ("created_at", "updated_at"):
                timestamp = datetime.fromisoformat(
                    record[field].replace("Z", "+00:00")
                )

                if (
                    timestamp.tzinfo is None
                    or timestamp.utcoffset() is None
                ):
                    raise ValueError(
                        f"Timezone missing from {field}"
                    )

    def _resolve_since(
        self,
        checkpoint,
        mode,
        since=None,
    ):
        """Determine the lower synchronization boundary."""

        if mode in ("preview", "backfill"):

            if since is None:
                raise ValueError(
                    "Historical synchronization "
                    "requires a cutoff"
                )

        elif mode == "incremental":

            if not checkpoint["backfill_completed"]:
                raise RuntimeError(
                    "Historical backfill must be "
                    "completed first"
                )

            last_synced = checkpoint["last_synced_at"]

            if last_synced is None:
                raise RuntimeError(
                    "No successful checkpoint exists"
                )

            since = last_synced - self.DEFAULT_OVERLAP

        else:
            raise ValueError(
                f"Unsupported synchronization mode: {mode}"
            )

        if (
            since.tzinfo is None
            or since.utcoffset() is None
        ):
            raise ValueError(
                "Synchronization cutoff must "
                "be timezone-aware"
            )

        since = since.astimezone(timezone.utc)

        if since >= datetime.now(timezone.utc):
            raise ValueError(
                "Synchronization cutoff must be in the past"
            )

        return since

    def backfill_issue_comments(self, repository_id, issue_number):
        """Retrieve historical comments without advancing checkpoints."""

        if type(issue_number) is not int or issue_number <= 0:
            raise ValueError("Issue number must be a positive integer")

        records_processed = 0
        batches_processed = 0

        expected_issue_url = (
            f"{self.client.BASE_URL}/repos/"
            f"{self.repository}/issues/{issue_number}"
        )

        with self.checkpoints.resource_lock(repository_id, "comments"):
            for batch in self.client.iter_issue_comment_pages(issue_number):

                self._validate_batch("comments", batch)

                for comment in batch:
                    if comment["issue_url"] != expected_issue_url:
                        raise ValueError(
                            "Comment belongs to an unexpected issue"
                        )

                stored = self.database.upsert_comments(
                    repository_id,
                    batch,
                )

                if stored != len(batch):
                    raise RuntimeError(
                        "Unexpected processed record count"
                    )

                records_processed += stored
                batches_processed += 1

        result = {
            "repository_id": repository_id,
            "repository": self.repository,
            "issue_number": issue_number,
            "resource_type": "comments",
            "mode": "targeted_backfill",
            "records_processed": records_processed,
            "batches_processed": batches_processed,
            "checkpoint_advanced": False,
            "status": "success",
        }

        logger.info("Targeted comment backfill completed: %s", result)

        return result
    
    def sync_resource(
        self,
        repository_id,
        resource_type,
        mode="backfill",
        since=None,
        max_batches=None,
    ):
        """Synchronize a repository resource in batches."""

        if mode not in (
            "preview",
            "backfill",
            "incremental",
        ):
            raise ValueError(
                f"Unsupported synchronization mode: {mode}"
            )

        if max_batches is not None:

            if mode != "preview":
                raise ValueError(
                    "Batch limits are permitted only "
                    "in preview mode"
                )

            if max_batches <= 0:
                raise ValueError(
                    "Batch limit must be positive"
                )

        extract_pages, store_batch = (
            self._get_resource_handlers(resource_type)
        )

        with self.checkpoints.resource_lock(repository_id, resource_type):
            return self._sync_locked(
                repository_id, resource_type, mode, since, max_batches,
                extract_pages, store_batch,
            )

    def _sync_locked(
        self, repository_id, resource_type, mode, since, max_batches,
        extract_pages, store_batch,
    ):
        """Synchronize while the caller holds the resource lock."""
        checkpoint = self.checkpoints.get_checkpoint(
            repository_id,
            resource_type,
        )

        if checkpoint is None:
            raise RuntimeError(
                f"Checkpoint not found: {resource_type}"
            )

        since = self._resolve_since(
            checkpoint,
            mode,
            since,
        )

        started_at = None
        records_processed = 0
        batches_processed = 0
        pages = None

        logger.info(
            "Starting %s synchronization: "
            "resource=%s, since=%s",
            mode,
            resource_type,
            since.isoformat(),
        )

        try:

            if mode != "preview":
                started_at = self.checkpoints.start_sync(
                    repository_id,
                    resource_type,
                )

            pages = extract_pages(since)

            for batch in pages:

                self._validate_batch(
                    resource_type,
                    batch,
                )

                stored = store_batch(
                    repository_id,
                    batch,
                )

                if stored != len(batch):
                    raise RuntimeError(
                        "Unexpected processed record count"
                    )

                records_processed += stored
                batches_processed += 1

                logger.info(
                    "Resource=%s | batch=%s | "
                    "processed=%s | total=%s",
                    resource_type,
                    batches_processed,
                    stored,
                    records_processed,
                )

                if (
                    max_batches is not None
                    and batches_processed >= max_batches
                ):
                    break

            if mode != "preview":
                self.checkpoints.complete_sync(
                    repository_id,
                    resource_type,
                    started_at,
                    records_processed=records_processed,
                    backfill_completed=(
                        mode == "backfill"
                    ),
                    coverage_start=(
                        since
                        if mode == "backfill"
                        else None
                    ),
                )

            result = {
                "repository_id": repository_id,
                "repository": self.repository,
                "resource_type": resource_type,
                "mode": mode,
                "since": since.isoformat(),
                "records_processed": records_processed,
                "batches_processed": batches_processed,
                "checkpoint_advanced": (
                    mode != "preview"
                ),
                "status": "success",
            }

            logger.info(
                "Synchronization completed: %s",
                result,
            )

            return result

        except Exception as error:

            if started_at is not None:

                try:
                    self.checkpoints.fail_sync(
                        repository_id,
                        resource_type,
                        started_at,
                        type(error).__name__,
                    )

                except Exception:
                    logger.exception(
                        "Unable to record checkpoint failure"
                    )

            logger.exception(
                "Synchronization failed: %s",
                resource_type,
            )

            raise

        finally:

            if pages is not None:
                close = getattr(pages, "close", None)

                if callable(close):
                    close()
