
from pathlib import Path

import pytest

from airflow.models import DagBag


DAG_ID = "repository_intelligence_backfill"

DAG_FILE = (
    Path(__file__).resolve().parents[1]
    / "dags"
    / "repository_intelligence_backfill.py"
)


@pytest.fixture(scope="module")
def backfill_dag():

    dag_bag = DagBag(
        dag_folder=str(DAG_FILE),
        include_examples=False,
    )

    assert not dag_bag.import_errors, (
        dag_bag.import_errors
    )

    dag = dag_bag.dags.get(DAG_ID)

    assert dag is not None

    return dag


def test_expected_tasks(backfill_dag):

    expected = {
        "resolve_configuration",
        "initialize_repository",
        "sync_issues",
        "sync_pull_requests",
        "sync_comments",
        "summarize",
    }

    assert set(backfill_dag.task_ids) == expected


def test_preview_is_default(backfill_dag):

    assert backfill_dag.params["mode"] == "preview"

    assert backfill_dag.params["lookback_days"] == 365

    assert backfill_dag.params["max_batches"] == 3


def test_concurrency_limits(backfill_dag):

    assert backfill_dag.max_active_runs == 1

    assert backfill_dag.max_active_tasks == 1


def test_retry_configuration(backfill_dag):

    assert backfill_dag.default_args["retries"] == 2


def test_resource_dependencies(backfill_dag):

    resource_tasks = (
        "sync_issues",
        "sync_pull_requests",
        "sync_comments",
    )

    for task_id in resource_tasks:

        task = backfill_dag.get_task(task_id)

        assert (
            "initialize_repository"
            in task.upstream_task_ids
        )

        assert (
            "resolve_configuration"
            in task.upstream_task_ids
        )

        assert (
            "summarize"
            in task.downstream_task_ids
        )


def test_summary_dependencies(backfill_dag):

    summary = backfill_dag.get_task("summarize")

    assert {
        "sync_issues",
        "sync_pull_requests",
        "sync_comments",
    }.issubset(summary.upstream_task_ids)
