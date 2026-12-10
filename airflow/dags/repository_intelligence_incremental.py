
import logging
from datetime import datetime, timedelta, timezone

from airflow.sdk import dag, task

logger = logging.getLogger(__name__)

REPOSITORY = "apache/airflow"
CONNECTION_ID = "repository_intelligence_db"


@dag(
    dag_id="repository_intelligence_incremental",
    description=(
        "Incrementally synchronize GitHub issues, "
        "pull requests, and comments"
    ),
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule="0 * * * *",
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "execution_timeout": timedelta(hours=3),
    },
    tags=[
        "github",
        "repository-intelligence",
        "incremental",
    ],
)
def repository_intelligence_incremental():

    @task
    def initialize_repository():
        from include.repository_intelligence.synchronizer import (
            ResourceSynchronizer,
        )

        synchronizer = ResourceSynchronizer(
            repository=REPOSITORY,
            conn_id=CONNECTION_ID,
        )

        return synchronizer.initialize_repository()

    @task
    def sync_resource(repository_id, resource_type):
        from include.repository_intelligence.synchronizer import (
            ResourceSynchronizer,
        )

        synchronizer = ResourceSynchronizer(
            repository=REPOSITORY,
            conn_id=CONNECTION_ID,
        )

        return synchronizer.sync_resource(
            repository_id=repository_id,
            resource_type=resource_type,
            mode="incremental",
        )

    @task
    def summarize(issues, pull_requests, comments):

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
            "Incremental synchronization completed"
        )

        logger.info("Repository: %s", REPOSITORY)

        for result in results:
            logger.info(
                "Resource: %s | "
                "Since: %s | "
                "Records processed: %s | "
                "Batches: %s | "
                "Checkpoint advanced: %s",
                result["resource_type"],
                result["since"],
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

        return {
            "repository": REPOSITORY,
            "mode": "incremental",
            "issues": issues,
            "pull_requests": pull_requests,
            "comments": comments,
            "total_records": total_records,
            "total_batches": total_batches,
        }

    repository_id = initialize_repository()

    issues = sync_resource.override(
        task_id="sync_issues"
    )(
        repository_id,
        "issues",
    )

    pull_requests = sync_resource.override(
        task_id="sync_pull_requests"
    )(
        repository_id,
        "pull_requests",
    )

    comments = sync_resource.override(
        task_id="sync_comments"
    )(
        repository_id,
        "comments",
    )

    summary = summarize(
        issues,
        pull_requests,
        comments,
    )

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


repository_intelligence_incremental()
