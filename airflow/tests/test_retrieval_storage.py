"""Integration tests. Run only against a fresh, isolated PostgreSQL 16 database."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import os
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import psycopg2
from psycopg2.errors import CheckViolation, ForeignKeyViolation
import pytest

from include.repository_intelligence.documentation_database import DocumentationDatabase
from include.repository_intelligence.retrieval_chunking import (
    DEFAULT_POLICY, build_extraction, extraction_fingerprint,
)
from include.repository_intelligence.retrieval_database import (
    ACQUISITION_LOCK,
    HTML_AUDIT_FIELDS,
    RetrievalDatabase,
    extraction_implementation_digest,
)
from include.repository_intelligence.retrieval_extraction import (
    Attribution, Block, BlockKind, BlockSlice, CoverageDiagnostic, CoverageOutcome,
    LiteralProjection, LogicalUnit, SourceIdentity, SourceKind, SourceLocator, SourceRevision,
    TextRange, UnitKind,
)
from include.repository_intelligence.retrieval_html import extract_narrative_html, html_profile


COMMIT = "a" * 40
HASH = "b" * 64
SCHEMAS = Path(__file__).resolve().parents[1] / "include/repository_intelligence/sql"
HTML_AUDIT = {field: 0 for field in HTML_AUDIT_FIELDS}


@pytest.fixture(scope="module")
def db():
    dsn = os.getenv("RETRIEVAL_TEST_DSN")
    if not dsn:
        pytest.skip("Set RETRIEVAL_TEST_DSN for an empty dedicated PostgreSQL 16 database")
    database = RetrievalDatabase(lambda: psycopg2.connect(dsn))
    with database.transaction() as cursor:
        cursor.execute("SELECT current_database(), current_setting('server_version_num')::integer")
        name, version = cursor.fetchone()
        assert name == "retrieval_storage_test" and 160000 <= version < 170000
        cursor.execute("SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
        assert cursor.fetchone()[0] == 0, "Use a fresh test database"
        for name in ("documentation_schema.sql", "documentation_openapi_schema.sql"):
            cursor.execute((SCHEMAS / name).read_text(encoding="utf-8"))
        cursor.execute("""
            WITH v AS (
                INSERT INTO documentation_versions (package, version, base_url)
                VALUES ('legacy', '1.0', 'https://example.test') RETURNING id
            ), a AS (
                INSERT INTO documentation_acquisition_runs (version_id, expected_documents)
                SELECT id, 1 FROM v RETURNING id, version_id
            ), d AS (
                INSERT INTO documentation_documents (version_id, document_path, source_filename, title, url)
                SELECT id, 'old', 'old', 'Old', 'https://example.test/current' FROM v RETURNING id, version_id
            ), r AS (
                INSERT INTO documentation_revisions
                  (document_id, version_id, acquisition_run_id, content_html, content_text, content_hash, retrieved_at)
                SELECT d.id, d.version_id, a.id, '<p>old</p>', 'old', repeat('b', 64), now()
                FROM d CROSS JOIN a RETURNING id, document_id, version_id, acquisition_run_id
            )
            INSERT INTO documentation_acquisition_items
                (acquisition_run_id, version_id, document_path, document_id, revision_id, processed_at)
            SELECT acquisition_run_id, version_id, 'old', document_id, id, now() FROM r
        """)
        cursor.execute((SCHEMAS / "documentation_retrieval_schema.sql").read_text(encoding="utf-8"))
    return database


def scalar(cursor, sql, args=()):
    cursor.execute(sql, args)
    return cursor.fetchone()[0]


def query(db, sql, args=()):
    with db.transaction() as cursor:
        cursor.execute(sql, args)
        return cursor.fetchall() if cursor.description else None


def reject(db, sql, args=()):
    with pytest.raises(psycopg2.IntegrityError):
        query(db, sql, args)


def generation(db, case, acquisition=None, exceptions=()):
    with db.generation_worker(case["version"], acquisition or case["run"],
                              case["html_profile"], case["api_profile"]) as worker:
        db.validate_generation(worker, html_audit=HTML_AUDIT, exception_ids=exceptions)
        return worker[1]


def allocate_run(cursor, version):
    return scalar(cursor, """INSERT INTO documentation_acquisition_runs
        (version_id, expected_documents, includes_openapi) VALUES (%s, 2, true) RETURNING id""", (version,))


def acquire(db, case, suffix="", *, include_spec=True, cursor=None):
    if cursor is None:
        with db.transaction() as transaction:
            return acquire(db, case, suffix, include_spec=include_spec, cursor=transaction)
    run = allocate_run(cursor, case["version"])
    observe(cursor, case, run, suffix, include_spec=include_spec)
    return run


def observe(cursor, case, run, suffix, *, include_spec=True):
    for path, document, revision in case["docs"]:
        cursor.execute("""INSERT INTO documentation_acquisition_items
            (acquisition_run_id, version_id, document_path) VALUES (%s, %s, %s)""",
                       (run, case["version"], path))
        cursor.execute("UPDATE documentation_documents SET url = %s WHERE id = %s",
                       (f"https://example.test/{path}{suffix}", document))
        cursor.execute("""UPDATE documentation_acquisition_items
            SET document_id = %s, revision_id = %s, processed_at = clock_timestamp()
            WHERE acquisition_run_id = %s AND document_path = %s""", (document, revision, run, path))
        if include_spec:
            cursor.execute("""INSERT INTO documentation_openapi_observations
                (acquisition_run_id, version_id, document_path, resource_id, revision_id, renderer)
                VALUES (%s, %s, %s, %s, %s, 'redoc')""",
                           (run, case["version"], path, case["resource"], case["api_revision"]))
    cursor.execute("""UPDATE documentation_acquisition_runs SET status = 'success',
        processed_documents = 2, unchanged_documents = 2, completed_at = clock_timestamp() WHERE id = %s""",
                   (run,))


@pytest.fixture
def case(db):
    result = {"package": uuid4().hex}
    with db.transaction() as cursor:
        result["version"] = scalar(cursor, """INSERT INTO documentation_versions (package, version, base_url)
            VALUES (%s, '1.0', 'https://example.test') RETURNING id""", (result["package"],))
        result["run"] = allocate_run(cursor, result["version"])
        result["docs"] = []
        for path in ("z", "a"):
            document = scalar(cursor, """INSERT INTO documentation_documents
                (version_id, document_path, source_filename, title, url)
                VALUES (%s, %s, %s, %s, 'https://example.test') RETURNING id""",
                              (result["version"], path, path, path))
            revision = scalar(cursor, """INSERT INTO documentation_revisions
                (document_id, version_id, acquisition_run_id, content_html, content_text, content_hash, retrieved_at)
                VALUES (%s, %s, %s, '<p>body</p>', 'body', %s, now()) RETURNING id""",
                              (document, result["version"], result["run"], HASH))
            result["docs"].append((path, document, revision))
        result["resource"] = scalar(cursor, """INSERT INTO documentation_openapi_resources (version_id, url)
            VALUES (%s, 'https://example.test/api.yaml') RETURNING id""", (result["version"],))
        result["api_revision"] = scalar(cursor, """INSERT INTO documentation_openapi_revisions
            (resource_id, version_id, acquisition_run_id, openapi_version, path_count, content_yaml,
             content_hash, retrieved_at)
            VALUES (%s, %s, %s, '3.1.0', 1, 'fixture', %s, now()) RETURNING id""",
                                       (result["resource"], result["version"], result["run"], HASH))
        observe(cursor, result, result["run"], "")
    result["html_profile"] = db.register_extraction_profile("html", "1", "bs4", "1", {}, {"html.py": b"code"})
    result["api_profile"] = db.register_extraction_profile("openapi", "1", "yaml", "1", {}, {"api.py": b"code"})
    result["search"] = db.register_search_profile("english", {})
    return result


def bundle(kind="narrative"):
    return {
        "unit": [{"key": "u", "unit_key": "evidence", "kind": kind, "ordinal": 0,
                  "title": "Evidence", "locator": "/p", "anchor": "evidence"}],
        "block": [{"key": "b", "owner_id": "u", "ordinal": 0, "kind": "paragraph",
                   "locator": "/p", "local_text": "Exact text", "display_payload": {"text": "Exact text"}}],
        "chunk": [{"key": "c", "unit_id": "u", "ordinal": 0, "indexed_text": "Exact text", "local_length": 10}],
        "chunk_slice": [{"chunk_id": "c", "block_id": "b", "ordinal": 0, "attribution": "local",
                         "start_char": 0, "end_char": 10}],
        "literal": [{"unit_id": "u", "block_id": "b", "locator": "/p", "literal_text": "Exact text"}],
        "identifier": [
            {"unit_id": "u", "block_id": "b", "kind": "environment", "value": "EXACT",
             "ordinal": n, "attribution": role, "locator": f"/p/{n}"}
            for n, role in enumerate(("local", "inherited", "expanded_reference"))
        ],
        "coverage": [{"locator": "/p", "diagnostic_key": "block", "outcome": "extracted", "substantive": True}],
    }


def complete(db, case, kind, revision, evidence=None):
    with db.extraction_worker(case["html_profile" if kind == "html" else "api_profile"],
                              kind, revision, COMMIT, False) as worker:
        return db.complete_extraction(worker, bundle() if evidence is None else evidence)


@pytest.fixture
def ready(db, case):
    case["html"] = complete(db, case, "html", case["docs"][0][2])
    case["zero"] = complete(db, case, "html", case["docs"][1][2], {
        "unit": [{"key": "context", "unit_key": "shell", "kind": "narrative", "ordinal": 0,
                  "title": "Reference", "locator": "/shell", "searchable": False}],
        "coverage": [{"locator": "/shell", "diagnostic_key": "shell", "outcome": "excluded", "substantive": False}],
    })
    case["api"] = complete(db, case, "openapi", case["api_revision"], bundle("openapi_operation"))
    return case


def test_reuse_snapshots_and_historical_urls(db, ready):
    first = generation(db, ready)
    assert db.publish(ready["version"], first, None) == "published"
    assert db.publish(ready["version"], first, None) == "published"
    second_run = acquire(db, ready, "-new")
    assert db.current_publication(ready["package"], "1.0") == (second_run, None)
    second = generation(db, ready, second_run)
    assert all(row[3] for row in db.generation_coverage(second))
    assert {row[2] for row in db.generation_coverage(second)} == {ready[k] for k in ("html", "zero", "api")}
    assert db.publish(ready["version"], first, first) == "stale"
    assert db.publish(ready["version"], second, None) == "stale"
    assert db.publish(ready["version"], second, first) == "published"
    html_chunk = query(db, "SELECT id FROM retrieval_chunk WHERE extraction_id=%s", (ready["html"],))[0][0]
    api_chunk = query(db, "SELECT id FROM retrieval_chunk WHERE extraction_id=%s", (ready["api"],))[0][0]
    assert db.citations(first, html_chunk)[0][:3] == (ready["run"], "z", "https://example.test/z")
    assert db.citations(second, html_chunk)[0][:3] == (second_run, "z", "https://example.test/z-new")
    assert [row[1:4] for row in db.citations(second, api_chunk)] == [
        ("a", "https://example.test/a-new", "https://example.test/api.yaml"),
        ("z", "https://example.test/z-new", "https://example.test/api.yaml"),
    ]
    assert [row[2] for row in db.exact_occurrences(second, "environment", "EXACT")].count("inherited") == 2
    assert db.exact_occurrences(second, "environment", "exact") == []


def test_concurrent_extraction_and_recovery(db, case):
    barrier = Barrier(2)
    revision = case["docs"][0][2]

    def write():
        with db.extraction_worker(case["html_profile"], "html", revision, COMMIT, False) as worker:
            assert not db.recover_interrupted("extraction", worker[1])
            barrier.wait(timeout=10)
            return db.complete_extraction(worker, bundle())

    with ThreadPoolExecutor(2) as pool:
        left, right = list(pool.map(lambda _: write(), range(2)))
    assert left == right == db.find_extraction(case["html_profile"], "html", revision)
    with db.extraction_worker(case["html_profile"], "html", case["docs"][1][2], COMMIT, True) as worker:
        worker[0].close()
        assert db.recover_interrupted("extraction", worker[1])
        assert not db.recover_interrupted("extraction", worker[1])
    with db.generation_worker(case["version"], case["run"], case["html_profile"], case["api_profile"]) as worker:
        assert not db.recover_interrupted("generation", worker[1])
        worker[0].close()
        assert db.recover_interrupted("generation", worker[1])


def test_publication_lock_and_compare_and_swap(db, ready):
    first, second = generation(db, ready), generation(db, ready)
    with db.transaction() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", (ACQUISITION_LOCK, ready["version"]))
        new_run = acquire(db, ready, cursor=cursor)
        assert db.publish(ready["version"], first, None) == "busy"
    assert db.publish(ready["version"], first, None) == "stale"
    assert db.publish(ready["version"], second, None) == "stale"
    candidates = [generation(db, ready, new_run), generation(db, ready, new_run)]
    with ThreadPoolExecutor(2) as pool:
        outcomes = list(pool.map(lambda candidate: db.publish(ready["version"], candidate, None), candidates))
    assert outcomes.count("published") == 1
    winner = db.current_publication(ready["package"], "1.0")[1]
    loser = next(candidate for candidate in candidates if candidate != winner)
    assert db.publish(ready["version"], loser, None) == "stale"
    assert db.publish(ready["version"], loser, winner) == "published"


def test_incomplete_generation_and_approved_coverage(db, case):
    with pytest.raises(CheckViolation):
        generation(db, case)
    html = bundle()
    html["coverage"][0].update(outcome="unsupported", recovered_content={"text": "Partial"})
    extraction = complete(db, case, "html", case["docs"][0][2], html)
    complete(db, case, "html", case["docs"][1][2])
    complete(db, case, "openapi", case["api_revision"])
    with pytest.raises(CheckViolation):
        generation(db, case)
    coverage_id, digest = query(db, """SELECT id,evidence_digest FROM retrieval_coverage
        WHERE extraction_id=%s""", (extraction,))[0]
    with pytest.raises(ForeignKeyViolation):
        db.approve_exception(coverage_id, HASH, "owner", "wrong evidence")
    approval = db.approve_exception(coverage_id, digest, "owner", "Reviewed partial evidence")
    assert db.publish(case["version"], generation(db, case, exceptions=[approval]), None) == "published"


def test_evaluation_is_pinned_to_published_membership(db, ready):
    active = generation(db, ready)
    candidate = generation(db, ready)
    with pytest.raises(CheckViolation):
        db.record_evaluation(candidate, ready["search"], "data", "judgments", "held_out", {}, [])
    assert db.publish(ready["version"], active, None) == "published"
    old_chunk = query(db, "SELECT id FROM retrieval_chunk WHERE extraction_id=%s", (ready["api"],))[0][0]
    later_run = acquire(db, ready, include_spec=False)
    later = generation(db, ready, later_run)
    assert db.publish(ready["version"], later, active) == "published"
    observations = [("q", {"text": "query"}, [(old_chunk, 1.0)])]
    evaluation = db.record_evaluation(active, ready["search"], "data", "judgments", "held_out", {}, observations)
    with pytest.raises(CheckViolation):
        db.record_evaluation(later, ready["search"], "data", "judgments", "held_out", {}, observations)
    for table in ("evaluation", "evaluation_query", "evaluation_hit"):
        key = "id" if table == "evaluation" else "evaluation_id"
        reject(db, f"DELETE FROM retrieval_{table} WHERE {key} = %s", (evaluation,))


def test_sealed_table_guards_and_profile_kinds(db, ready):
    candidate = generation(db, ready)
    assert db.publish(ready["version"], candidate, None) == "published"
    with pytest.raises(ForeignKeyViolation):
        with db.extraction_worker(ready["api_profile"], "html", ready["docs"][0][2], COMMIT, False):
            pytest.fail("Wrong-kind profile admitted")
    with pytest.raises(ForeignKeyViolation):
        with db.generation_worker(ready["version"], ready["run"], ready["api_profile"], ready["html_profile"]):
            pytest.fail("Swapped profiles admitted")
    for statement, args in [
        ("UPDATE retrieval_extraction_profile SET config='{}' WHERE id=%s", (ready["html_profile"],)),
        ("DELETE FROM retrieval_search_profile WHERE id=%s", (ready["search"],)),
        ("UPDATE retrieval_extraction SET sealed_at=NULL WHERE id=%s", (ready["html"],)),
        ("UPDATE retrieval_extraction_attempt SET status='failed' WHERE id=(SELECT attempt_id FROM retrieval_extraction WHERE id=%s)", (ready["html"],)),
        ("UPDATE retrieval_unit SET title='rewrite' WHERE extraction_id=%s", (ready["html"],)),
        ("UPDATE retrieval_block SET local_text='rewrite' WHERE extraction_id=%s", (ready["html"],)),
        ("DELETE FROM retrieval_literal WHERE extraction_id=%s", (ready["html"],)),
        ("DELETE FROM retrieval_identifier WHERE extraction_id=%s", (ready["html"],)),
        ("DELETE FROM retrieval_chunk_slice WHERE extraction_id=%s", (ready["html"],)),
        ("UPDATE retrieval_chunk SET indexed_text='rewrite' WHERE extraction_id=%s", (ready["html"],)),
        ("UPDATE retrieval_coverage SET outcome='excluded' WHERE extraction_id=%s", (ready["html"],)),
        ("DELETE FROM retrieval_generation_member WHERE generation_id=%s", (candidate,)),
        ("UPDATE retrieval_generation SET validation_detail='{}' WHERE id=%s", (candidate,)),
        ("UPDATE retrieval_generation SET first_published_at=now() WHERE id=%s", (candidate,)),
        ("UPDATE retrieval_publication SET published_at=now() WHERE version_id=%s", (ready["version"],)),
        ("UPDATE documentation_acquisition_items SET observed_url='https://example.test/false' WHERE acquisition_run_id=%s", (ready["run"],)),
        ("UPDATE documentation_openapi_resources SET url='https://example.test/false' WHERE id=%s", (ready["resource"],)),
    ]:
        reject(db, statement, args)


@pytest.mark.parametrize(("group", "changes"), [
    ("unit", {"ordinal": -1}), ("unit", {"kind": "unknown"}),
    ("unit", {"unit_key": ""}), ("unit", {"locator": ""}), ("unit", {"searchable": False}),
    ("unit", {"kind": "configuration", "subject_release": "1.0"}), ("unit", {"metadata": []}),
    ("block", {"kind": ""}), ("chunk", {"local_length": 50}),
    ("block", {"locator": ""}), ("block", {"provenance": []}),
    ("chunk", {"ordinal": -1}), ("chunk", {"local_length": 9}),
    ("chunk_slice", {"end_char": 100}), ("chunk_slice", {"start_char": -1}),
    ("chunk_slice", {"end_char": 0}), ("chunk_slice", {"attribution": "shared"}),
    ("chunk_slice", {"ordinal": -1}),
    ("identifier", {"kind": "configuration_key"}), ("identifier", {"attribution": "unknown"}),
    ("identifier", {"attribution": "shared"}), ("identifier", {"ordinal": -1}),
    ("identifier", {"kind": ""}), ("identifier", {"value": ""}), ("identifier", {"locator": ""}),
    ("coverage", {"outcome": "unknown"}), ("literal", {"literal_text": ""}),
    ("coverage", {"locator": ""}), ("coverage", {"diagnostic_key": ""}), ("coverage", {"detail": []}),
])
def test_invalid_output_rolls_back(db, case, group, changes):
    evidence = deepcopy(bundle())
    evidence[group][0].update(changes)
    revision = case["docs"][0][2]
    with pytest.raises(psycopg2.IntegrityError):
        complete(db, case, "html", revision, evidence)
    assert db.find_extraction(case["html_profile"], "html", revision) is None


def test_implementation_digest_and_historical_revision_identity(db, case):
    first_files = {"helper.py": b"a", "extract.py": b"b"}
    assert extraction_implementation_digest(first_files) == extraction_implementation_digest(
        dict(reversed(list(first_files.items())))
    )
    first_profile = db.register_extraction_profile("html", "1", "bs4", "1", {}, first_files)
    assert first_profile != db.register_extraction_profile(
        "html", "1", "bs4", "1", {}, {**first_files, "helper.py": b"c"}
    )
    case["html_profile"] = first_profile
    _, doc, revision = case["docs"][0]
    output_a = complete(db, case, "html", revision)
    with db.extraction_worker(first_profile, "html", revision, "c" * 40, True) as worker:
        assert db.complete_extraction(worker, bundle()) == output_a
    with db.transaction() as cursor:
        revisions = []
        for content_hash in ("d" * 64, HASH):
            revisions.append(scalar(cursor, """INSERT INTO documentation_revisions
                (document_id, version_id, acquisition_run_id, content_html, content_text, content_hash, retrieved_at)
                VALUES (%s, %s, %s, '<p>body</p>', 'body', %s, now()) RETURNING id""",
                                    (doc, case["version"], case["run"], content_hash)))
    assert len({output_a, *(complete(db, case, "html", item) for item in revisions)}) == 3
    with db.extraction_worker(first_profile, "html", revision, COMMIT, False) as worker:
        changed = bundle()
        changed["unit"][0]["title"] = "Non-deterministic output"
        with pytest.raises(ValueError, match="differs"):
            db.complete_extraction(worker, changed)


def test_shared_body_and_release_note_metadata(db, case):
    evidence = bundle("python_symbol")
    evidence["unit"].append({
        "key": "other", "unit_key": "python:other", "kind": "python_symbol",
        "parent_id": "u", "ordinal": 1, "title": "Other", "locator": "/method",
    })
    evidence["unit"].append({
        "key": "note", "unit_key": "note", "kind": "narrative", "ordinal": 2, "title": "Note",
        "locator": "/note", "searchable": False, "subject_release": "0.9", "subject_date": "2026-01-01",
    })
    evidence["shared_body"] = [{"symbol_id": "other", "block_id": "b"}]
    evidence["chunk"].append({
        "key": "shared", "unit_id": "other", "ordinal": 0, "indexed_text": "Exact text", "local_length": 0,
    })
    evidence["chunk_slice"].append({
        "chunk_id": "shared", "ordinal": 0, "block_id": "b", "attribution": "shared",
        "start_char": 0, "end_char": 10,
    })
    evidence["identifier"].append({
        "unit_id": "other", "block_id": "b", "kind": "symbol", "value": "Exact",
        "ordinal": 0, "attribution": "shared", "locator": "/p/shared",
    })
    extraction = complete(db, case, "html", case["docs"][0][2], evidence)
    assert query(db, """SELECT attribution FROM retrieval_identifier
        WHERE extraction_id=%s AND value='Exact'""", (extraction,)) == [("shared",)]
    assert query(db, """SELECT subject_release, subject_date::text FROM retrieval_unit
        WHERE extraction_id=%s AND unit_key='note'""", (extraction,)) == [("0.9", "2026-01-01")]
    reject(db, "DELETE FROM retrieval_shared_body WHERE extraction_id=%s", (extraction,))
    invalid = deepcopy(evidence)
    invalid["unit"][1]["kind"] = "narrative"
    with pytest.raises(CheckViolation):
        complete(db, case, "html", case["docs"][1][2], invalid)


def test_uncommitted_output_is_not_reusable(db, case):
    revision = case["docs"][0][2]
    with db.extraction_worker(case["html_profile"], "html", revision, COMMIT, False) as (connection, attempt):
        with pytest.raises(CheckViolation, match="sealed with"):
            with connection, connection.cursor() as cursor:
                cursor.execute("""INSERT INTO retrieval_extraction
                    (attempt_id, profile_id, html_revision_id, output_digest) VALUES (%s, %s, %s, %s)""",
                               (attempt, case["html_profile"], revision, HASH))
        assert db.find_extraction(case["html_profile"], "html", revision) is None
        with connection.cursor() as cursor:
            cursor.execute("""INSERT INTO retrieval_extraction
                (attempt_id, profile_id, html_revision_id, output_digest) VALUES (%s, %s, %s, %s)""",
                           (attempt, case["html_profile"], revision, HASH))
        connection.close()
        assert db.recover_interrupted("extraction", attempt)
    assert db.find_extraction(case["html_profile"], "html", revision) is None


def test_invalid_members_and_validation_seal(db, ready):
    alternate = db.register_extraction_profile("html", "2", "bs4", "1", {}, {"html.py": b"code"})
    alternate_case = {**ready, "html_profile": alternate}
    wrong = complete(db, alternate_case, "html", ready["docs"][0][2])
    with db.generation_worker(ready["version"], ready["run"], ready["html_profile"], ready["api_profile"]) as worker:
        reject(db, "INSERT INTO retrieval_generation_member VALUES (%s,%s)", (worker[1], wrong))
        reject(db, """UPDATE retrieval_generation SET status='validated', finished_at=now(),
            manifest_digest=%s,validation_detail='{}' WHERE id=%s""", (HASH, worker[1]))
        reject(db, "UPDATE retrieval_generation SET html_profile_id=%s WHERE id=%s", (alternate, worker[1]))
        with pytest.raises(ValueError, match="whole-snapshot"):
            db.validate_generation(worker, html_audit={})
        db.validate_generation(worker, html_audit=HTML_AUDIT)
        reject(db, "UPDATE retrieval_generation_member SET extraction_id=%s WHERE generation_id=%s",
               (wrong, worker[1]))
    reject(db, "DELETE FROM retrieval_generation WHERE id=%s", (worker[1],))


def test_profile_and_cross_source_guardrails(db, case):
    for statement, args in [
        ("""INSERT INTO retrieval_extraction_profile
            (kind,fingerprint,implementation_digest,algorithm_version,parser,parser_version,config)
            VALUES ('html','invalid',%s,'1','p','1','{}')""", (HASH,)),
        ("INSERT INTO retrieval_search_profile (fingerprint,text_config,settings) VALUES (%s,'english','[]')",
         (HASH,)),
        ("""INSERT INTO retrieval_extraction_attempt
            (profile_id,kind,html_revision_id,openapi_revision_id,git_commit,implementation_dirty)
            VALUES (%s,'html',%s,%s,%s,false)""",
         (case["html_profile"], case["docs"][0][2], case["api_revision"], COMMIT)),
        ("""INSERT INTO retrieval_extraction_attempt
            (profile_id,kind,git_commit,implementation_dirty) VALUES (%s,'html',%s,false)""",
         (case["html_profile"], COMMIT)),
        ("""INSERT INTO retrieval_extraction_attempt
            (profile_id,kind,html_revision_id,git_commit,implementation_dirty,status)
            VALUES (%s,'html',%s,%s,false,'completed')""",
         (case["html_profile"], case["docs"][0][2], COMMIT)),
    ]:
        reject(db, statement, args)
    extraction = complete(db, case, "html", case["docs"][0][2])
    reject(db, """INSERT INTO retrieval_unit
        (extraction_id,unit_key,kind,ordinal,title,locator)
        VALUES (%s,'late','narrative',99,'Late','/late')""", (extraction,))


def test_legacy_url_is_unknown_and_cannot_be_backfilled_from_current_metadata(db):
    row = query(db, """SELECT i.acquisition_run_id, i.observed_url, d.url
        FROM documentation_acquisition_items i JOIN documentation_documents d ON d.id=i.document_id
        JOIN documentation_versions v ON v.id=i.version_id WHERE v.package='legacy'""")[0]
    assert row[1:] == (None, "https://example.test/current")
    reject(db, "UPDATE documentation_acquisition_items SET observed_url=%s WHERE acquisition_run_id=%s",
           (row[2], row[0]))


def test_conflicting_specification_revisions_reject_generation(db, ready):
    with db.transaction() as cursor:
        run = acquire(db, ready, include_spec=False, cursor=cursor)
        second = scalar(cursor, """INSERT INTO documentation_openapi_revisions
            (resource_id,version_id,acquisition_run_id,openapi_version,path_count,content_yaml,content_hash,retrieved_at)
            VALUES (%s,%s,%s,'3.1.0',1,'different',%s,now()) RETURNING id""",
                        (ready["resource"], ready["version"], run, "d" * 64))
        for path, revision in [("a", second), ("z", ready["api_revision"])]:
            cursor.execute("""INSERT INTO documentation_openapi_observations
                (acquisition_run_id,version_id,document_path,resource_id,revision_id,renderer)
                VALUES (%s,%s,%s,%s,%s,'redoc')""",
                           (run, ready["version"], path, ready["resource"], revision))
    complete(db, ready, "openapi", second, bundle("openapi_operation"))
    with pytest.raises(CheckViolation):
        generation(db, ready, run)


def test_existing_acquisition_writer_records_each_observed_url(db, case):
    writer = DocumentationDatabase()
    writer.hook = SimpleNamespace(get_conn=db.connect)
    document = {
        "package": case["package"], "version": "1.0", "document_path": "z",
        "source_filename": "z", "title": "Page", "is_generated_api": False,
        "content_html": "<p>body</p>", "content_text": "body", "content_hash": HASH,
        "retrieved_at": datetime.now(timezone.utc), "openapi": None,
    }
    for suffix in ("old", "new"):
        document["url"] = f"https://example.test/{suffix}"
        with writer.acquisition_lock(case["version"]) as connection:
            run = writer.start_acquisition(case["version"], [document], includes_openapi=True,
                                           connection=connection)
            result = writer.store_document(case["version"], run, document, connection=connection)
            assert result["revision_id"] == case["docs"][0][2]
            retry = writer.store_document(case["version"], run, document, connection=connection)
            assert retry["already_processed"]
            writer.complete_acquisition(run, connection=connection)
    assert query(db, """SELECT observed_url FROM documentation_acquisition_items
        WHERE version_id=%s AND document_path='z' ORDER BY acquisition_run_id""", (case["version"],)) == [
        ("https://example.test/z",), ("https://example.test/old",), ("https://example.test/new",),
    ]


def test_replay_preserves_published_data_and_installation_marker(db, ready):
    active = generation(db, ready)
    assert db.publish(ready["version"], active, None) == "published"
    marker = query(db, "SELECT * FROM retrieval_schema_installation")
    before = query(db, "SELECT * FROM retrieval_publication")
    with db.transaction() as cursor:
        cursor.execute((SCHEMAS / "documentation_retrieval_schema.sql").read_text(encoding="utf-8"))
    assert query(db, "SELECT * FROM retrieval_schema_installation") == marker
    assert query(db, "SELECT * FROM retrieval_publication") == before


def test_common_chunk_bundle_seals_and_matches_postgresql_lengths(db, case):
    source = SourceIdentity(SourceKind.HTML, case["package"], "1.0", "z")
    files = {"fixture.py": b"chunk contract"}
    profile = db.register_extraction_profile("html", "test", "fixture", "1",
                                             DEFAULT_POLICY.profile_config(), files)
    fingerprint = extraction_fingerprint("html", "test", "fixture", "1", {}, files)
    assert query(db, "SELECT fingerprint FROM retrieval_extraction_profile WHERE id = %s", (profile,)) == [
        (fingerprint,)
    ]
    revision = SourceRevision(source, case["docs"][0][2], fingerprint)
    heading = Block(BlockKind.PARAGRAPH, SourceLocator("/h"), "Na\u0308me 🧪", "Na\u0308me 🧪", local=False)
    parent = LogicalUnit(source.logical_key(UnitKind.NARRATIVE, semantic=("parent",)), UnitKind.NARRATIVE,
                         "Parent", SourceLocator("/parent"), (heading,), searchable=False)
    code_text = "界" * 3000 + "\nERROR: 🧪\n" + "a" * 3000 + "\n"
    code = Block(BlockKind.CODE, SourceLocator("/c"), code_text, {"code": code_text})
    child = LogicalUnit(
        source.logical_key(UnitKind.NARRATIVE, semantic=("child",)), UnitKind.NARRATIVE,
        "Child", SourceLocator("/child"), (code,), parent_key=parent.key,
        context=(BlockSlice(parent.ref(heading), TextRange(0, len(heading.search_text)), Attribution.INHERITED),),
    )
    child = replace(child, literals=(LiteralProjection(child.ref(code), SourceLocator("/error"), "ERROR: 🧪"),))
    coverage = (CoverageDiagnostic(SourceLocator("/"), "fixture", CoverageOutcome.EXTRACTED, True),)
    result = build_extraction(revision, (parent, child), coverage)
    assert len(result.chunks) == 2
    with db.extraction_worker(profile, "html", revision.revision_id, COMMIT, False) as worker:
        extraction = db.complete_extraction(worker, result.to_storage_rows())
    rows = query(db, """SELECT indexed_text,local_length,indexed_length FROM retrieval_chunk
        WHERE extraction_id=%s ORDER BY ordinal""", (extraction,))
    assert rows == [(chunk.indexed_text, chunk.local_length, chunk.indexed_length) for chunk in result.chunks]
    assert query(db, "SELECT literal_text FROM retrieval_literal WHERE extraction_id=%s", (extraction,)) == [
        ("ERROR: 🧪",)
    ]


def test_narrative_html_bundle_seals_and_preserves_attribution(db, case):
    inputs, fingerprint = html_profile({"fixture.py": b"narrative HTML contract"})
    profile = db.register_extraction_profile(**inputs)
    source = SourceIdentity(SourceKind.HTML, case["package"], "1.0", "z")
    revision = SourceRevision(source, case["docs"][0][2], fingerprint)
    result = extract_narrative_html(
        revision, '<section id="guide"><h1>Guide</h1><section id="example"><h2>Example</h2>'
        '<p>Run <code>EXACT_NAME</code>.</p><pre>  ERROR\n</pre></section></section>', title="Fixture",
    )
    with db.extraction_worker(profile, "html", revision.revision_id, COMMIT, False) as worker:
        extraction = db.complete_extraction(worker, result.to_storage_rows())
    assert query(db, """SELECT c.indexed_text, u.anchor FROM retrieval_chunk c
        JOIN retrieval_unit u ON u.id=c.unit_id WHERE c.extraction_id=%s""", (extraction,)) == [
        ("Guide\nExample\nRun EXACT_NAME.\n  ERROR\n", "example"),
    ]
    assert query(db, """SELECT value,attribution FROM retrieval_identifier
        WHERE extraction_id=%s""", (extraction,)) == [("EXACT_NAME", "local")]


def test_configuration_bundle_seals_with_scoped_keys_and_field_occurrences(db, case):
    inputs, fingerprint = html_profile({"fixture.py": b"configuration contract"})
    profile = db.register_extraction_profile(**inputs)
    source = SourceIdentity(SourceKind.HTML, case["package"], "1.0", "configurations-ref")
    revision = SourceRevision(source, case["docs"][0][2], fingerprint)
    result = extract_narrative_html(
        revision, '<section id="group"><h3>[logging]</h3><section id="remote">'
        '<span id="config-logging-remote"></span><h4>remote</h4><dl class="field-list">'
        '<dt>Default :</dt><dd></dd><dt>Environment Variable :</dt>'
        '<dd><code>AIRFLOW__LOGGING__REMOTE</code></dd></dl></section></section>',
        title="Configuration Reference",
    )
    with db.extraction_worker(profile, "html", revision.revision_id, COMMIT, False) as worker:
        extraction = db.complete_extraction(worker, result.to_storage_rows())
    rows = query(db, """SELECT i.kind,i.value,i.context_key,i.attribution,i.block_id IS NOT NULL
        FROM retrieval_identifier i WHERE i.extraction_id=%s ORDER BY i.ordinal""", (extraction,))
    assert rows == [
        ("configuration_key", "remote", "logging", "local", True),
        ("environment_variable", "AIRFLOW__LOGGING__REMOTE", "", "local", True),
    ]
    row, = query(db, """SELECT u.anchor,u.aliases,u.metadata->'fields'->0->'values'->0->>'state',
            p.searchable,c.indexed_text
        FROM retrieval_chunk c JOIN retrieval_unit u ON u.id=c.unit_id
        JOIN retrieval_unit p ON p.id=u.parent_id WHERE c.extraction_id=%s""", (extraction,))
    assert row[:4] == ("remote", ["config-logging-remote"], "empty", False)
    assert row[4].startswith("[logging]\nremote\n")


def test_python_api_bundle_seals_with_shared_body_and_symbol_attribution(db, case):
    inputs, fingerprint = html_profile({"fixture.py": b"Python API contract"})
    profile = db.register_extraction_profile(**inputs)
    source = SourceIdentity(SourceKind.HTML, case["package"], "1.0", "_api/example/index")
    revision = SourceRevision(source, case["docs"][0][2], fingerprint)
    result = extract_narrative_html(
        revision, '<section id="module-example"><h1>example</h1><dl class="py function">'
        '<dt id="example.first"><span class="sig-name">first</span>()</dt>'
        '<dt id="example.second"><span class="sig-name">second</span>()</dt>'
        '<dd><p>One <code>EXACT</code> description.</p></dd></dl></section>',
        title="Example module",
    )
    with db.extraction_worker(profile, "html", revision.revision_id, COMMIT, False) as worker:
        extraction = db.complete_extraction(worker, result.to_storage_rows())
    shared = query(db, """SELECT u.title,b.local_text FROM retrieval_shared_body s
        JOIN retrieval_unit u ON u.id=s.symbol_id JOIN retrieval_block b ON b.id=s.block_id
        WHERE s.extraction_id=%s ORDER BY u.title""", (extraction,))
    assert shared == [("example.first", "One EXACT description."), ("example.second", "One EXACT description.")]
    assert query(db, """SELECT count(*) FROM retrieval_block
        WHERE extraction_id=%s AND local_text='One EXACT description.'""", (extraction,)) == [(1,)]
    assert query(db, """SELECT count(*) FROM retrieval_identifier
        WHERE extraction_id=%s AND value='EXACT' AND attribution='shared'""", (extraction,)) == [(2,)]


def test_release_note_bundle_seals_with_subject_metadata_and_reference(db, case):
    inputs, fingerprint = html_profile({"fixture.py": b"release-note contract"})
    profile = db.register_extraction_profile(**inputs)
    source = SourceIdentity(SourceKind.HTML, case["package"], "1.0", "release_notes")
    report = extract_narrative_html(
        SourceRevision(source, case["docs"][0][2], fingerprint),
        '<section id="release"><h2>Airflow 0.9.0 (2026-01-01)</h2>'
        '<section id="fixes"><h3>Bug Fixes</h3><ul><li>Fix <code>token</code> '
        '<a href="https://github.com/apache/airflow/pull/123">#123</a>.</li></ul></section></section>',
        title="Release Notes",
    )
    with db.extraction_worker(profile, "html", report.revision.revision_id, COMMIT, False) as worker:
        extraction = db.complete_extraction(worker, report.to_storage_rows())
    assert query(db, """SELECT v.version,u.subject_release,u.subject_date::text,u.anchor,
        u.metadata->'github_references'->0->>'kind',c.indexed_text
        FROM retrieval_chunk c JOIN retrieval_unit u ON u.id=c.unit_id
        JOIN retrieval_extraction e ON e.id=c.extraction_id
        JOIN documentation_revisions r ON r.id=e.html_revision_id
        JOIN documentation_versions v ON v.id=r.version_id
        WHERE c.extraction_id=%s""", (extraction,)) == [
        ("1.0", "0.9.0", "2026-01-01", "fixes", "pull_request",
         "Airflow 0.9.0 (2026-01-01)\nBug Fixes\nFix token #123."),
    ]
