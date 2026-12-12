from datetime import datetime, timedelta, timezone

from airflow.sdk import Param, dag, get_current_context, task
from airflow.providers.postgres.hooks.postgres import PostgresHook
from psycopg2 import connect

from include.repository_intelligence.retrieval_database import RetrievalDatabase
from include.repository_intelligence.retrieval_generation import (
    GIT_COMMIT, RELEASE_SELECTOR, RetrievalGenerationBuilder, implementation_provenance,
)


class RetrievalPostgresHook(PostgresHook):
    def _create_connection(self, conn_args):
        # Retrieval storage uses psycopg2 session controls and JSON adapters.
        return connect(**conn_args)


@dag(
    dag_id="repository_intelligence_retrieval_generation",
    description="Build a retrieval generation for a stored Apache Airflow acquisition",
    schedule=None,
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    tags=["repository-intelligence", "documentation", "retrieval"],
    params={
        "release": Param("stable", type="string", pattern=RELEASE_SELECTOR,
                         description="Exact stored release, or highest eligible stored numeric release."),
        "acquisition_id": Param(None, type=["null", "integer"], minimum=1,
                                description="Optional eligible acquisition to pin for an exact release."),
        "git_commit": Param(None, type=["null", "string"], pattern=GIT_COMMIT,
                            description="Implementation commit when Git metadata is unavailable to the worker."),
        "implementation_dirty": Param(None, type=["null", "boolean"],
                                       description="Whether the relevant implementation has uncommitted changes."),
    },
)
def repository_intelligence_retrieval_generation():
    @task(retries=0, execution_timeout=timedelta(hours=2))
    def build_retrieval_generation():
        params = get_current_context()["params"]
        provenance = implementation_provenance(params["git_commit"], params["implementation_dirty"])
        hook = RetrievalPostgresHook(postgres_conn_id="repository_intelligence_db")
        builder = RetrievalGenerationBuilder(RetrievalDatabase(hook.get_conn), provenance)
        return builder.build("apache-airflow", params["release"], params["acquisition_id"])

    build_retrieval_generation()


repository_intelligence_retrieval_generation()
