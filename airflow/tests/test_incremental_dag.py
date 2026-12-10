
from datetime import timedelta
from pathlib import Path

import pytest

from airflow.models import DagBag


DAG_ID = "repository_intelligence_incremental"

DAG_FILE = (
    Path(__file__).resolve().parents[1]
    / "dags"
    / "repository_intelligence_incremental.py"
)


@pytest.fixture(scope="module")
def dag():
    dag_bag = DagBag(
        dag_folder=str(DAG_FILE),
        include_examples=False,
    )

    assert not dag_bag.import_errors

    instance = dag_bag.dags.get(DAG_ID)

    assert instance is not None

    return instance


def test_dag_loads(dag):
    assert dag.dag_id == DAG_ID


def test_task_inventory(dag):
    assert set(dag.task_ids) == {
        "initialize_repository",
        "sync_issues",
        "sync_pull_requests",
        "sync_comments",
        "summarize",
    }


def test_initialization_dependencies(dag):
    task = dag.get_task("initialize_repository")

    assert task.upstream_task_ids == set()

    assert task.downstream_task_ids == {
        "sync_issues",
        "sync_pull_requests",
        "sync_comments",
    }


def test_resource_dependencies(dag):
    for task_id in (
        "sync_issues",
        "sync_pull_requests",
        "sync_comments",
    ):
        task = dag.get_task(task_id)

        assert task.upstream_task_ids == {
            "initialize_repository",
        }

        assert task.downstream_task_ids == {
            "summarize",
        }


def test_summary_dependencies(dag):
    task = dag.get_task("summarize")

    assert task.upstream_task_ids == {
        "sync_issues",
        "sync_pull_requests",
        "sync_comments",
    }

    assert task.downstream_task_ids == set()


def test_concurrency_configuration(dag):
    assert dag.max_active_runs == 1
    assert dag.max_active_tasks == 1


def test_catchup_disabled(dag):
    assert dag.catchup is False


def test_task_retry_configuration(dag):
    for task in dag.tasks:
        assert task.retries == 2

        assert task.retry_delay == timedelta(
            minutes=5
        )


def test_task_execution_timeout(dag):
    for task in dag.tasks:
        assert task.execution_timeout == timedelta(
            hours=3
        )


def test_hourly_schedule(dag):
    assert dag.timetable.can_be_scheduled is True
    assert dag.timetable.expression == "0 * * * *"