
import logging
from datetime import datetime, timedelta, timezone

from airflow.sdk import dag, task, Param, get_current_context


logger = logging.getLogger(__name__)

REPOSITORY = "apache/airflow"
CONNECTION_ID = "repository_intelligence_db"


@dag(
    dag_id="repository_intelligence_backfill",
    description=(
        "Ingest historical GitHub issues, pull requests, "
        "and comments into PostgreSQL"
    ),
    start_date=datetime(
        2026, 1, 1,
        tzinfo=timezone.utc,
    ),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "execution_timeout": timedelta(hours=3),
    },
    params={
        "mode": Param(
            "preview",
            type="string",
            enum=["preview", "backfill"],
            description=(
                "Preview processes limited batches without "
                "advancing synchronization checkpoints."
            ),
        ),
        "lookback_days": Param(
            365,
            type="integer",
            minimum=1,
            maximum=365,
            description=(
                "Number of historical days to ingest, "
                "based on record update timestamps."
            ),
        ),
        "max_batches": Param(
            3,
            type="integer",
            minimum=1,
            maximum=100,
            description=(
                "Maximum batches per resource. "
                "Used only in preview mode."
            ),
        ),
    },
    tags=[
        "github",
        "repository-intelligence",
        "backfill",
    ],
)
def repository_intelligence_backfill():

    @task
    def resolve_configuration():
        """Resolve a consistent historical extraction window."""

        context = get_current_context()
        params = context["params"]

        mode = params["mode"]
        lookback_days = params["lookback_days"]

        # Use the DAG run's logical date so task retries
        # retain the same historical cutoff.
        reference_time = context["logical_date"]

        if reference_time is None:
            raise ValueError(
                "DAG run requires a logical date"
            )

        # Normalize the Airflow datetime to a standard
        # timezone-aware Python datetime in UTC.
        reference_time = datetime.fromtimestamp(
            reference_time.timestamp(),
            tz=timezone.utc,
        )

        since = reference_time - timedelta(
            days=lookback_days
        )

        if since.tzinfo is None or since.utcoffset() is None:
            raise ValueError(
                "Historical cutoff must be timezone-aware"
            )

        max_batches = (
            params["max_batches"]
            if mode == "preview"
            else None
        )

        configuration = {
            "repository": REPOSITORY,
            "mode": mode,
            "lookback_days": lookback_days,
            "since": since.isoformat(),
            "max_batches": max_batches,
        }

        logger.info(
            "Backfill configuration: %s",
            configuration,
        )

        return configuration

    @task
    def initialize_repository(configuration):
        """Persist repository metadata and checkpoints."""

        from include.repository_intelligence.synchronizer import (
            ResourceSynchronizer,
        )

        synchronizer = ResourceSynchronizer(
            repository=configuration["repository"],
            conn_id=CONNECTION_ID,
        )

        repository_id = (
            synchronizer.initialize_repository()
        )

        return repository_id

    @task
    def sync_resource(
        repository_id,
        configuration,
        resource_type,
    ):
        """Synchronize one GitHub resource category."""

        from include.repository_intelligence.synchronizer import (
            ResourceSynchronizer,
        )

        synchronizer = ResourceSynchronizer(
            repository=configuration["repository"],
            conn_id=CONNECTION_ID,
        )

        since = datetime.fromisoformat(
            configuration["since"]
        )

        return synchronizer.sync_resource(
            repository_id=repository_id,
            resource_type=resource_type,
            mode=configuration["mode"],
            since=since,
            max_batches=configuration["max_batches"],
        )

    @task
    def summarize(
        configuration,
        issues,
        pull_requests,
        comments,
    ):
        """Summarize resource synchronization results."""

        results = [
            issues,
            pull_requests,
            comments,
        ]

        total_records = sum(
            result["records_processed"]
            for result in results
        )

        total_batches = sum(
            result["batches_processed"]
            for result in results
        )

        logger.info(
            "Repository: %s",
            configuration["repository"],
        )

        logger.info(
            "Mode: %s",
            configuration["mode"],
        )

        logger.info(
            "Historical cutoff: %s",
            configuration["since"],
        )

        for result in results:
            logger.info(
                "%s: %s records across %s batches | "
                "checkpoint advanced: %s",
                result["resource_type"],
                result["records_processed"],
                result["batches_processed"],
                result["checkpoint_advanced"],
            )

        logger.info(
            "Total records processed: %s",
            total_records,
        )

        logger.info(
            "Total batches processed: %s",
            total_batches,
        )

        summary = {
            "repository": configuration["repository"],
            "mode": configuration["mode"],
            "since": configuration["since"],
            "issues": issues["records_processed"],
            "pull_requests": (
                pull_requests["records_processed"]
            ),
            "comments": comments["records_processed"],
            "total_records": total_records,
            "total_batches": total_batches,
        }

        logger.info(
            "Synchronization summary: %s",
            summary,
        )

        return summary

    configuration = resolve_configuration()

    repository_id = initialize_repository(
        configuration
    )

    issues = sync_resource.override(
        task_id="sync_issues"
    )(
        repository_id,
        configuration,
        "issues",
    )

    pull_requests = sync_resource.override(
        task_id="sync_pull_requests"
    )(
        repository_id,
        configuration,
        "pull_requests",
    )

    comments = sync_resource.override(
        task_id="sync_comments"
    )(
        repository_id,
        configuration,
        "comments",
    )

    summary = summarize(
        configuration,
        issues,
        pull_requests,
        comments,
    )

    configuration >> repository_id

    repository_id >> [
        issues,
        pull_requests,
        comments,
    ]

    [
        issues,
        pull_requests,
        comments,
    ] >> summary


repository_intelligence_backfill()
