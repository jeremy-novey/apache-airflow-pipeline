import logging
from datetime import datetime, timedelta, timezone

from airflow.sdk import dag, task, Param, get_current_context


logger = logging.getLogger(__name__)

REPOSITORY = "apache/airflow"
CONNECTION_ID = "repository_intelligence_db"


@dag(
    dag_id="repository_intelligence_comment_backfill",
    description=(
        "Retrieve historical GitHub comments for selected "
        "issues without modifying synchronization checkpoints"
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
        "execution_timeout": timedelta(hours=1),
    },
    params={
        "issue_numbers": Param(
            [],
            type="array",
            items={
                "type": "integer",
                "minimum": 1,
            },
            uniqueItems=True,
            maxItems=100,
            description=(
                "GitHub issue numbers for which to retrieve "
                "all historical discussion comments."
            ),
        ),
    },
    tags=[
        "github",
        "repository-intelligence",
        "backfill",
        "data-enrichment",
    ],
)
def repository_intelligence_comment_backfill():

    @task
    def resolve_configuration():
        """Validate requested issue numbers."""

        context = get_current_context()
        issue_numbers = context["params"]["issue_numbers"]

        if not issue_numbers:
            raise ValueError(
                "At least one issue number is required"
            )

        configuration = {
            "repository": REPOSITORY,
            "issue_numbers": issue_numbers,
        }

        logger.info(
            "Targeted backfill configuration: %s",
            configuration,
        )

        return configuration

    @task
    def resolve_repository(configuration):
        """Validate repository identity and stored issues."""

        from contextlib import closing

        from airflow.providers.postgres.hooks.postgres import (
            PostgresHook,
        )

        from include.repository_intelligence.github_client import (
            GitHubClient,
        )

        client = GitHubClient(
            repository=configuration["repository"]
        )

        repository = client.get_repository()

        if repository["full_name"] != configuration["repository"]:
            raise ValueError("Unexpected GitHub repository")

        repository_id = repository["id"]

        hook = PostgresHook(
            postgres_conn_id=CONNECTION_ID
        )

        with closing(hook.get_conn()) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT full_name
                    FROM repositories
                    WHERE id = %s
                    """,
                    (repository_id,),
                )

                stored_repository = cursor.fetchone()

                if (
                    stored_repository is None
                    or stored_repository[0]
                    != configuration["repository"]
                ):
                    raise ValueError(
                        "Repository is not initialized locally"
                    )

                cursor.execute(
                    """
                    SELECT number
                    FROM issues
                    WHERE repository_id = %s
                      AND number = ANY(%s)
                    """,
                    (
                        repository_id,
                        configuration["issue_numbers"],
                    ),
                )

                stored_numbers = {
                    row[0] for row in cursor.fetchall()
                }

        missing_numbers = sorted(
            set(configuration["issue_numbers"])
            - stored_numbers
        )

        if missing_numbers:
            raise ValueError(
                f"Issues not stored locally: {missing_numbers}"
            )

        logger.info(
            "Validated repository ID: %s",
            repository_id,
        )

        return repository_id

    @task
    def backfill_comments(repository_id, configuration):
        """Retrieve comments for each requested issue."""

        from include.repository_intelligence.synchronizer import (
            ResourceSynchronizer,
        )

        synchronizer = ResourceSynchronizer(
            repository=configuration["repository"],
            conn_id=CONNECTION_ID,
        )

        results = []

        for issue_number in configuration["issue_numbers"]:
            result = synchronizer.backfill_issue_comments(
                repository_id=repository_id,
                issue_number=issue_number,
            )

            results.append(result)

        return results

    @task
    def summarize(configuration, results):
        """Summarize targeted comment retrieval."""

        total_records = sum(
            result["records_processed"]
            for result in results
        )

        total_batches = sum(
            result["batches_processed"]
            for result in results
        )

        for result in results:
            logger.info(
                "Issue #%s: %s comments across %s batches",
                result["issue_number"],
                result["records_processed"],
                result["batches_processed"],
            )

        summary = {
            "repository": configuration["repository"],
            "issues_processed": len(results),
            "total_records": total_records,
            "total_batches": total_batches,
            "checkpoint_advanced": False,
            "results": results,
        }

        logger.info(
            "Targeted backfill summary: %s",
            summary,
        )

        return summary

    configuration = resolve_configuration()

    repository_id = resolve_repository(
        configuration
    )

    results = backfill_comments(
        repository_id,
        configuration,
    )

    summary = summarize(
        configuration,
        results,
    )

    configuration >> repository_id >> results >> summary


repository_intelligence_comment_backfill()