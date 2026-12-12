
import logging
from datetime import datetime, timezone, timedelta
from airflow.sdk import dag, task

from include.repository_intelligence.github_client import (
    GitHubClient,
)

logger = logging.getLogger(__name__)

REPOSITORY = "apache/airflow"
SAMPLE_SIZE = 250


@dag(
    dag_id="repository_intelligence_ingestion",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
    },
    tags=["github", "repository-intelligence"],
)

def repository_intelligence_ingestion():

    @task
    def extract():
        client = GitHubClient(REPOSITORY)

        return {
            "repository": client.get_repository(),
            "issues": client.get_issues(SAMPLE_SIZE),
            "pull_requests": client.get_pull_requests(
                SAMPLE_SIZE
            ),
            "comments": client.get_comments(SAMPLE_SIZE),
        }

    @task
    def validate(data):
        if not isinstance(data["repository"], dict):
            raise ValueError("Invalid repository metadata")

        if data["repository"].get("full_name") != REPOSITORY:
            raise ValueError("Unexpected repository")

        required_fields = {
            "issues": {"id", "number", "title", "updated_at"},
            "pull_requests": {
                "id", "number", "title", "updated_at"
            },
            "comments": {"id", "body", "updated_at", "issue_url"},
        }

        for category, fields in required_fields.items():
            records = data[category]

            if not isinstance(records, list):
                raise ValueError(
                    f"Invalid response for {category}"
                )

            for record in records:
                if not fields.issubset(record):
                    raise ValueError(
                        f"Missing fields in {category}"
                    )

            logger.info(
                "Validated %s %s",
                len(records),
                category,
            )

        return data


    @task
    def store(data):
        from include.repository_intelligence.database import (
            RepositoryDatabase,
        )

        database = RepositoryDatabase()

        repository_id = database.upsert_repository(
            data["repository"]
        )

        issues_count = database.upsert_issues(
            repository_id,
            data["issues"],
        )

        pull_requests_count = database.upsert_pull_requests(
            repository_id,
            data["pull_requests"],
        )

        comments_count = database.upsert_comments(
            repository_id,
            data["comments"],
        )

        return {
            "repository": data["repository"]["full_name"],
            "repository_id": repository_id,
            "issues": issues_count,
            "pull_requests": pull_requests_count,
            "comments": comments_count,
        }

    @task
    def summarize(stats):
        logger.info("REPOSITORY INGESTION SUMMARY")
        logger.info("-" * 40)

        logger.info(
            "Repository: %s",
            stats["repository"],
        )

        logger.info(
            "Issues processed: %s",
            stats["issues"],
        )

        logger.info(
            "Pull requests processed: %s",
            stats["pull_requests"],
        )

        logger.info(
            "Comments processed: %s",
            stats["comments"],
        )

        total = (
            stats["issues"]
            + stats["pull_requests"]
            + stats["comments"]
        )

        logger.info("Total activity processed: %s", total)


    extracted = extract()
    validated = validate(extracted)
    stored = store(validated)
    summary = summarize(stored)

    extracted >> validated >> stored >> summary


repository_intelligence_ingestion()
