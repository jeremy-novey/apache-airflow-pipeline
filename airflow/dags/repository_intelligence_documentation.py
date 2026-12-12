from datetime import datetime, timedelta, timezone

from airflow.sdk import Param, dag, get_current_context, task

from include.repository_intelligence.documentation_synchronizer import (
    DocumentationSynchronizer,
)


@dag(
    dag_id="repository_intelligence_documentation",
    description="Acquire versioned Apache Airflow documentation",
    schedule=None,
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    tags=["repository-intelligence", "documentation"],
    params={
        "versions": Param(
            ["stable"],
            type="array",
            items={
                "type": "string",
                "pattern": r"^(stable|[0-9]+\.[0-9]+\.[0-9]+)$",
            },
            minItems=1,
            uniqueItems=True,
            description=(
                "Airflow documentation versions to acquire. "
                "Use stable or explicit release versions."
            ),
        ),
    },
)
def repository_intelligence_documentation():

    @task(
        retries=0,
        execution_timeout=timedelta(hours=2),
    )
    def acquire_documentation():
        context = get_current_context()
        versions = context["params"]["versions"]

        synchronizer = DocumentationSynchronizer()
        results = []

        for version in versions:
            result = synchronizer.synchronize_version(
                version=version,
            )
            results.append(result)

        return results

    acquire_documentation()


repository_intelligence_documentation()