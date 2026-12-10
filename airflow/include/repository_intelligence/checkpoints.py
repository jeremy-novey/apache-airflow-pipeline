import hashlib
from contextlib import contextmanager, closing

from airflow.providers.postgres.hooks.postgres import (
    PostgresHook,
)

from datetime import datetime, timezone

class CheckpointManager:
    """Manage persistent repository synchronization state."""

    RESOURCE_TYPES = (
        "issues",
        "pull_requests",
        "comments",
    )


    @contextmanager
    def resource_lock(self, repository_id, resource_type):
        """Hold a nonblocking session lock for one repository resource."""
        if resource_type not in self.RESOURCE_TYPES:
            raise ValueError(f"Unsupported resource: {resource_type}")
        identity = f"repository-intelligence:{repository_id}:{resource_type}"
        key = int.from_bytes(
            hashlib.sha256(identity.encode()).digest()[:8],
            byteorder="big", signed=True,
        )
        with closing(self.hook.get_conn()) as connection:
            connection.autocommit = True
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_try_advisory_lock(%s::bigint)", (key,))
                if not cursor.fetchone()[0]:
                    raise RuntimeError(
                        f"Synchronization lock busy: {repository_id}/{resource_type}"
                    )
            # Closing this dedicated session releases its lock, even on error.
            yield

    def start_sync(self, repository_id, resource_type):
        """Record the beginning of a synchronization attempt."""

        started_at = datetime.now(timezone.utc)

        sql = """
            UPDATE sync_checkpoints
            SET
                status = 'running',
                last_run_started_at = %s,
                last_run_completed_at = NULL,
                error_message = NULL,
                updated_at = NOW()
            WHERE repository_id = %s
              AND resource_type = %s
            RETURNING last_run_started_at;
        """

        result = self.hook.get_first(
            sql,
            parameters=(
                started_at,
                repository_id,
                resource_type,
            ),
        )

        if result is None:
            raise ValueError(
                f"Checkpoint not found: {resource_type}"
            )

        return result[0]




    def complete_sync(
        self,
        repository_id,
        resource_type,
        started_at,
        records_processed,
        backfill_completed=False,
        coverage_start=None,
    ):
        if records_processed < 0:
            raise ValueError(
                "Records processed cannot be negative"
            )

        if backfill_completed:

            if coverage_start is None:
                raise ValueError(
                    "Backfill requires a coverage start"
                )

            if (
                coverage_start.tzinfo is None
                or coverage_start.utcoffset() is None
            ):
                raise ValueError(
                    "Coverage start must be timezone-aware"
                )

            if coverage_start >= started_at:
                raise ValueError(
                    "Coverage start must precede "
                    "synchronization start"
                )

        elif coverage_start is not None:
            raise ValueError(
                "Only backfill may set coverage start"
            )

        sql = """
            UPDATE sync_checkpoints
            SET last_synced_at = GREATEST(
                    last_synced_at, %s
                ),
                last_run_completed_at = NOW(),
                backfill_completed = (
                    backfill_completed OR %s
                ),
                coverage_start = CASE
                    WHEN %s THEN %s::TIMESTAMPTZ
                    ELSE coverage_start
                END,
                status = 'success',
                records_processed = %s,
                error_message = NULL,
                updated_at = NOW()
            WHERE repository_id = %s
              AND resource_type = %s
              AND status = 'running'
              AND last_run_started_at = %s
            RETURNING last_synced_at;
        """

        result = self.hook.get_first(
            sql,
            parameters=(
                started_at,
                backfill_completed,
                backfill_completed,
                coverage_start,
                records_processed,
                repository_id,
                resource_type,
                started_at,
            ),
        )

        if result is None:
            raise RuntimeError(
                "Cannot complete synchronization: "
                "checkpoint missing or attempt superseded"
            )

        return result[0]

    def fail_sync(
        self,
        repository_id,
        resource_type,
        started_at,
        error_message,
    ):
        """Record a failed synchronization attempt."""

        sql = """
            UPDATE sync_checkpoints
            SET
                status = 'failed',
                last_run_completed_at = NOW(),
                error_message = %s,
                updated_at = NOW()
            WHERE repository_id = %s
              AND resource_type = %s
              AND status = 'running'
              AND last_run_started_at = %s
            RETURNING repository_id;
        """

        result = self.hook.get_first(
            sql,
            parameters=(
                str(error_message)[:2000],
                repository_id,
                resource_type,
                started_at,
            ),
        )

        return result is not None


    def __init__(
        self,
        conn_id="repository_intelligence_db",
    ):
        self.hook = PostgresHook(
            postgres_conn_id=conn_id
        )

    def initialize(self, repository_id):
        """Create missing synchronization checkpoints."""

        sql = """
            INSERT INTO sync_checkpoints (
                repository_id,
                resource_type
            )
            VALUES
                (%s, 'issues'),
                (%s, 'pull_requests'),
                (%s, 'comments')
            ON CONFLICT (
                repository_id,
                resource_type
            ) DO NOTHING;
        """

        self.hook.run(
            sql,
            parameters=(
                repository_id,
                repository_id,
                repository_id,
            ),
        )



    def get_checkpoint(
        self,
        repository_id,
        resource_type,
    ):
        sql = """
            SELECT
                repository_id,
                resource_type,
                last_synced_at,
                last_run_started_at,
                last_run_completed_at,
                backfill_completed,
                status,
                records_processed,
                error_message,
                coverage_start
            FROM sync_checkpoints
            WHERE repository_id = %s
              AND resource_type = %s;
        """

        result = self.hook.get_first(
            sql,
            parameters=(
                repository_id,
                resource_type,
            ),
        )

        if result is None:
            return None

        columns = (
            "repository_id",
            "resource_type",
            "last_synced_at",
            "last_run_started_at",
            "last_run_completed_at",
            "backfill_completed",
            "status",
            "records_processed",
            "error_message",
            "coverage_start",
        )

        return dict(zip(columns, result))

    def get_all_checkpoints(self, repository_id):
        """Retrieve all resource synchronization states."""

        return {
            resource_type: self.get_checkpoint(
                repository_id,
                resource_type,
            )
            for resource_type in self.RESOURCE_TYPES
        }
