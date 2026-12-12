"""Build DAG and reproducible implementation input tests without a database."""

from copy import deepcopy
from pathlib import Path

import pytest
from airflow.exceptions import ParamValidationError
from airflow.models import DagBag

from include.repository_intelligence.retrieval_extraction import SourceKind
from include.repository_intelligence.retrieval_generation import (
    IMPLEMENTATION_FILES, ImplementationProvenance, implementation_manifests, implementation_provenance,
)
from include.repository_intelligence.retrieval_html import html_profile
from include.repository_intelligence.retrieval_openapi import openapi_profile


def test_implementation_profiles_only_track_selected_sources(tmp_path):
    for name in set(IMPLEMENTATION_FILES[SourceKind.HTML]) | set(IMPLEMENTATION_FILES[SourceKind.OPENAPI]):
        (tmp_path / name).write_bytes(name.encode())
    before = implementation_manifests(tmp_path)
    (tmp_path / "unrelated.md").write_bytes(b"unrelated")
    assert implementation_manifests(tmp_path) == before
    (tmp_path / "retrieval_html.py").write_bytes(b"changed HTML implementation")
    after = implementation_manifests(tmp_path)
    assert html_profile(before[SourceKind.HTML])[1] != html_profile(after[SourceKind.HTML])[1]
    assert openapi_profile(before[SourceKind.OPENAPI])[1] == openapi_profile(after[SourceKind.OPENAPI])[1]


def test_deployed_worker_requires_honest_provenance_if_checkout_is_missing(tmp_path):
    with pytest.raises(ValueError, match="Git metadata"):
        implementation_provenance(root=tmp_path)
    with pytest.raises(ValueError, match="boolean"):
        implementation_provenance("a" * 40)
    assert implementation_provenance("a" * 40, False) == ImplementationProvenance("a" * 40, False)


def test_build_dag_parses_and_enforces_manual_parameters():
    dag_path = Path(__file__).resolve().parents[1] / "dags/repository_intelligence_retrieval_generation.py"
    bag = DagBag(dag_folder=str(dag_path), include_examples=False)
    assert not bag.import_errors
    dag = bag.dags["repository_intelligence_retrieval_generation"]
    assert list(dag.task_dict) == ["build_retrieval_generation"]
    assert dag.max_active_runs == 1
    assert type(dag.timetable).__name__ == "NullTimetable"
    params = deepcopy(dag.params)
    assert params["release"] == "stable"
    params["release"] = "3.4.1"
    params["acquisition_id"] = 34
    assert params.validate()["release"] == "3.4.1"
    for key, value in (("release", "latest"), ("acquisition_id", 0), ("git_commit", "invalid"),
                       ("implementation_dirty", "yes")):
        with pytest.raises(ParamValidationError):
            params[key] = value
