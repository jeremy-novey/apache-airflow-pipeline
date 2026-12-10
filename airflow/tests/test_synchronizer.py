
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from include.repository_intelligence.synchronizer import (
    ResourceSynchronizer,
)


MODULE = "include.repository_intelligence.synchronizer"

REPOSITORY_ID = 12345

SINCE = datetime(
    2026, 11, 1,
    tzinfo=timezone.utc,
)

STARTED_AT = datetime(
    2026, 12, 9,
    tzinfo=timezone.utc,
)


def make_issue(record_id):
    return {
        "id": record_id,
        "number": record_id,
        "title": f"Test issue {record_id}",
        "state": "open",
        "html_url": "https://example.invalid/issue",
        "created_at": "2026-11-01T00:00:00Z",
        "updated_at": "2026-12-01T00:00:00Z",
    }


@pytest.fixture
def synchronizer():

    with (
        patch(f"{MODULE}.GitHubClient"),
        patch(f"{MODULE}.RepositoryDatabase"),
        patch(f"{MODULE}.CheckpointManager"),
    ):
        instance = ResourceSynchronizer()

    instance.checkpoints.get_checkpoint.return_value = {
        "backfill_completed": False,
        "last_synced_at": None,
    }

    instance.checkpoints.start_sync.return_value = (
        STARTED_AT
    )

    instance.database.upsert_issues.side_effect = (
        lambda repository_id, records: len(records)
    )

    return instance


def test_initialize_repository(synchronizer):

    repository = {
        "id": REPOSITORY_ID,
        "full_name": "apache/airflow",
    }

    synchronizer.client.get_repository.return_value = (
        repository
    )

    synchronizer.database.upsert_repository.return_value = (
        REPOSITORY_ID
    )

    result = synchronizer.initialize_repository()

    assert result == REPOSITORY_ID

    synchronizer.database.upsert_repository.assert_called_once_with(
        repository
    )

    synchronizer.checkpoints.initialize.assert_called_once_with(
        REPOSITORY_ID
    )

    synchronizer.checkpoints.complete_sync.assert_not_called()


def test_successful_backfill(synchronizer):

    first_batch = [
        make_issue(1),
        make_issue(2),
    ]

    second_batch = [
        make_issue(3),
    ]

    synchronizer.client.iter_issue_pages.return_value = iter([
        first_batch,
        second_batch,
    ])

    result = synchronizer.sync_resource(
        REPOSITORY_ID,
        "issues",
        mode="backfill",
        since=SINCE,
    )

    assert result["repository_id"] == REPOSITORY_ID
    assert result["repository"] == "apache/airflow"
    assert result["resource_type"] == "issues"
    assert result["mode"] == "backfill"
    assert result["since"] == SINCE.isoformat()
    assert result["records_processed"] == 3
    assert result["batches_processed"] == 2
    assert result["checkpoint_advanced"] is True
    assert result["status"] == "success"

    synchronizer.client.iter_issue_pages.assert_called_once_with(
        SINCE
    )

    synchronizer.checkpoints.start_sync.assert_called_once_with(
        REPOSITORY_ID,
        "issues",
    )

    assert synchronizer.database.upsert_issues.call_count == 2

    synchronizer.database.upsert_issues.assert_any_call(
        REPOSITORY_ID,
        first_batch,
    )

    synchronizer.database.upsert_issues.assert_any_call(
        REPOSITORY_ID,
        second_batch,
    )

    synchronizer.checkpoints.complete_sync.assert_called_once_with(
        REPOSITORY_ID,
        "issues",
        STARTED_AT,
        records_processed=3,
        backfill_completed=True,
        coverage_start=SINCE,
    )

    synchronizer.checkpoints.fail_sync.assert_not_called()


def test_preview_does_not_advance_checkpoint(synchronizer):

    synchronizer.client.iter_issue_pages.return_value = iter([
        [make_issue(1)],
        [make_issue(2)],
        [make_issue(3)],
    ])

    result = synchronizer.sync_resource(
        REPOSITORY_ID,
        "issues",
        mode="preview",
        since=SINCE,
        max_batches=2,
    )

    assert result["records_processed"] == 2
    assert result["batches_processed"] == 2
    assert result["checkpoint_advanced"] is False

    assert synchronizer.database.upsert_issues.call_count == 2

    synchronizer.checkpoints.start_sync.assert_not_called()
    synchronizer.checkpoints.complete_sync.assert_not_called()
    synchronizer.checkpoints.fail_sync.assert_not_called()


def test_batch_limit_rejected_for_backfill(synchronizer):

    with pytest.raises(ValueError):
        synchronizer.sync_resource(
            REPOSITORY_ID,
            "issues",
            mode="backfill",
            since=SINCE,
            max_batches=2,
        )

    synchronizer.checkpoints.start_sync.assert_not_called()


def test_storage_failure_preserves_checkpoint(synchronizer):

    synchronizer.client.iter_issue_pages.return_value = iter([
        [make_issue(1)],
        [make_issue(2)],
    ])

    synchronizer.database.upsert_issues.side_effect = [
        1,
        RuntimeError("Simulated database failure"),
    ]

    with pytest.raises(RuntimeError):
        synchronizer.sync_resource(
            REPOSITORY_ID,
            "issues",
            mode="backfill",
            since=SINCE,
        )

    synchronizer.checkpoints.complete_sync.assert_not_called()

    synchronizer.checkpoints.fail_sync.assert_called_once_with(
        REPOSITORY_ID,
        "issues",
        STARTED_AT,
        "RuntimeError",
    )


def test_invalid_record_rejected(synchronizer):

    synchronizer.client.iter_issue_pages.return_value = iter([
        [{"id": 1}],
    ])

    with pytest.raises(ValueError):
        synchronizer.sync_resource(
            REPOSITORY_ID,
            "issues",
            mode="backfill",
            since=SINCE,
        )

    synchronizer.database.upsert_issues.assert_not_called()
    synchronizer.checkpoints.complete_sync.assert_not_called()
    synchronizer.checkpoints.fail_sync.assert_called_once()


def test_incremental_requires_backfill(synchronizer):

    with pytest.raises(RuntimeError):
        synchronizer.sync_resource(
            REPOSITORY_ID,
            "issues",
            mode="incremental",
        )

    synchronizer.checkpoints.start_sync.assert_not_called()


def test_incremental_overlap(synchronizer):

    synchronizer.checkpoints.get_checkpoint.return_value = {
        "backfill_completed": True,
        "last_synced_at": STARTED_AT,
    }

    synchronizer.client.iter_issue_pages.return_value = iter([])

    result = synchronizer.sync_resource(
        REPOSITORY_ID,
        "issues",
        mode="incremental",
    )

    expected_since = (
        STARTED_AT - timedelta(minutes=15)
    )

    synchronizer.client.iter_issue_pages.assert_called_once_with(
        expected_since
    )

    assert result["records_processed"] == 0
    assert result["checkpoint_advanced"] is True

    synchronizer.checkpoints.complete_sync.assert_called_once_with(
        REPOSITORY_ID,
        "issues",
        STARTED_AT,
        records_processed=0,
        backfill_completed=False,
        coverage_start=None,
    )

    synchronizer.checkpoints.fail_sync.assert_not_called()


def test_unsupported_resource(synchronizer):

    with pytest.raises(ValueError):
        synchronizer.sync_resource(
            REPOSITORY_ID,
            "invalid_resource",
            mode="backfill",
            since=SINCE,
        )

    synchronizer.checkpoints.start_sync.assert_not_called()


def test_storage_precedes_checkpoint(synchronizer):

    events = []

    def store(repository_id, records):
        events.append("store")
        return len(records)

    def complete(*args, **kwargs):
        events.append("complete")

    synchronizer.database.upsert_issues.side_effect = store

    synchronizer.checkpoints.complete_sync.side_effect = (
        complete
    )

    synchronizer.client.iter_issue_pages.return_value = iter([
        [make_issue(1)],
        [make_issue(2)],
    ])

    synchronizer.sync_resource(
        REPOSITORY_ID,
        "issues",
        mode="backfill",
        since=SINCE,
    )

    assert events == [
        "store",
        "store",
        "complete",
    ]


def test_lock_contention_preserves_checkpoint(synchronizer):
    synchronizer.checkpoints.resource_lock.return_value.__enter__.side_effect = RuntimeError('lock busy')
    with pytest.raises(RuntimeError, match='lock busy'):
        synchronizer.sync_resource(REPOSITORY_ID, 'issues', mode='backfill', since=SINCE)
    synchronizer.checkpoints.get_checkpoint.assert_not_called()
    synchronizer.checkpoints.start_sync.assert_not_called()
    synchronizer.checkpoints.complete_sync.assert_not_called()
    synchronizer.checkpoints.fail_sync.assert_not_called()
    synchronizer.client.iter_issue_pages.assert_not_called()
    synchronizer.database.upsert_issues.assert_not_called()


@pytest.mark.parametrize('mode', ['backfill', 'preview', 'incremental'])
def test_lock_covers_entire_sync(synchronizer, mode):
    from contextlib import contextmanager
    events = []
    @contextmanager
    def lock(repo, resource):
        assert (repo, resource) == (REPOSITORY_ID, 'issues')
        events.append('acquire')
        try:
            yield
        finally:
            events.append('release')
    def checkpoint(*args):
        events.append('read')
        return {'backfill_completed': True, 'last_synced_at': STARTED_AT}
    def store(repo, records):
        events.append('store')
        return len(records)
    synchronizer.checkpoints.resource_lock.side_effect = lock
    synchronizer.checkpoints.get_checkpoint.side_effect = checkpoint
    synchronizer.checkpoints.start_sync.side_effect = lambda *a: events.append('start') or STARTED_AT
    synchronizer.checkpoints.complete_sync.side_effect = lambda *a, **kw: events.append('complete')
    synchronizer.database.upsert_issues.side_effect = store
    synchronizer.client.iter_issue_pages.return_value = iter([[make_issue(1)]])
    synchronizer.sync_resource(REPOSITORY_ID, 'issues', mode=mode, since=SINCE if mode != 'incremental' else None)
    assert events == (['acquire', 'read', 'store', 'release'] if mode == 'preview' else ['acquire', 'read', 'start', 'store', 'complete', 'release'])


def test_failure_recorded_before_lock_release(synchronizer):
    from contextlib import contextmanager
    events = []
    @contextmanager
    def lock(*args):
        events.append('acquire')
        try:
            yield
        finally:
            events.append('release')
    synchronizer.checkpoints.resource_lock.side_effect = lock
    synchronizer.checkpoints.fail_sync.side_effect = lambda *a: events.append('fail')
    synchronizer.client.iter_issue_pages.return_value = iter([[make_issue(1)]])
    synchronizer.database.upsert_issues.side_effect = RuntimeError('storage failed')
    with pytest.raises(RuntimeError, match='storage failed'):
        synchronizer.sync_resource(REPOSITORY_ID, 'issues', mode='backfill', since=SINCE)
    assert events == ['acquire', 'fail', 'release']
    synchronizer.checkpoints.complete_sync.assert_not_called()
TARGET_ISSUE = 42136
TARGET_ISSUE_URL = (
    "https://api.github.com/repos/apache/airflow/issues/42136"
)


def make_comment(record_id, issue_url=TARGET_ISSUE_URL):
    return {
        "id": record_id,
        "body": f"Test comment {record_id}",
        "issue_url": issue_url,
        "html_url": f"https://example.invalid/comment/{record_id}",
        "created_at": "2024-09-10T00:00:00Z",
        "updated_at": "2024-09-10T00:00:00Z",
    }


def assert_checkpoints_unchanged(synchronizer):
    synchronizer.checkpoints.initialize.assert_not_called()
    synchronizer.checkpoints.get_checkpoint.assert_not_called()
    synchronizer.checkpoints.start_sync.assert_not_called()
    synchronizer.checkpoints.complete_sync.assert_not_called()
    synchronizer.checkpoints.fail_sync.assert_not_called()


def test_targeted_comment_backfill(synchronizer):
    synchronizer.client.BASE_URL = "https://api.github.com"

    first_batch = [make_comment(1), make_comment(2)]
    second_batch = [make_comment(3)]

    synchronizer.client.iter_issue_comment_pages.return_value = iter([
        first_batch,
        second_batch,
    ])

    synchronizer.database.upsert_comments.side_effect = (
        lambda repository_id, records: len(records)
    )

    result = synchronizer.backfill_issue_comments(
        REPOSITORY_ID, TARGET_ISSUE
    )

    assert result == {
        "repository_id": REPOSITORY_ID,
        "repository": "apache/airflow",
        "issue_number": TARGET_ISSUE,
        "resource_type": "comments",
        "mode": "targeted_backfill",
        "records_processed": 3,
        "batches_processed": 2,
        "checkpoint_advanced": False,
        "status": "success",
    }

    synchronizer.client.iter_issue_comment_pages.assert_called_once_with(
        TARGET_ISSUE
    )

    synchronizer.checkpoints.resource_lock.assert_called_once_with(
        REPOSITORY_ID, "comments"
    )

    assert synchronizer.database.upsert_comments.call_count == 2

    synchronizer.database.upsert_comments.assert_any_call(
        REPOSITORY_ID, first_batch
    )

    synchronizer.database.upsert_comments.assert_any_call(
        REPOSITORY_ID, second_batch
    )

    assert_checkpoints_unchanged(synchronizer)


def test_targeted_comment_empty_conversation(synchronizer):
    synchronizer.client.BASE_URL = "https://api.github.com"
    synchronizer.client.iter_issue_comment_pages.return_value = iter([])

    result = synchronizer.backfill_issue_comments(
        REPOSITORY_ID, TARGET_ISSUE
    )

    assert result["records_processed"] == 0
    assert result["batches_processed"] == 0
    assert result["status"] == "success"

    synchronizer.database.upsert_comments.assert_not_called()
    assert_checkpoints_unchanged(synchronizer)


@pytest.mark.parametrize(
    "issue_number", [0, -1, None, "42136", 1.5, True]
)
def test_targeted_comment_invalid_issue(synchronizer, issue_number):
    with pytest.raises(ValueError, match="positive integer"):
        synchronizer.backfill_issue_comments(
            REPOSITORY_ID, issue_number
        )

    synchronizer.checkpoints.resource_lock.assert_not_called()
    synchronizer.client.iter_issue_comment_pages.assert_not_called()
    synchronizer.database.upsert_comments.assert_not_called()

    assert_checkpoints_unchanged(synchronizer)


def test_targeted_comment_wrong_issue(synchronizer):
    synchronizer.client.BASE_URL = "https://api.github.com"

    synchronizer.client.iter_issue_comment_pages.return_value = iter([
        [
            make_comment(1),
            make_comment(
                2,
                "https://api.github.com/repos/apache/airflow/issues/999",
            ),
        ],
    ])

    with pytest.raises(ValueError, match="unexpected issue"):
        synchronizer.backfill_issue_comments(
            REPOSITORY_ID, TARGET_ISSUE
        )

    synchronizer.database.upsert_comments.assert_not_called()
    assert_checkpoints_unchanged(synchronizer)


def test_targeted_comment_invalid_record(synchronizer):
    synchronizer.client.BASE_URL = "https://api.github.com"

    synchronizer.client.iter_issue_comment_pages.return_value = iter([
        [{"id": 1}],
    ])

    with pytest.raises(ValueError):
        synchronizer.backfill_issue_comments(
            REPOSITORY_ID, TARGET_ISSUE
        )

    synchronizer.database.upsert_comments.assert_not_called()
    assert_checkpoints_unchanged(synchronizer)


def test_targeted_comment_storage_failure(synchronizer):
    synchronizer.client.BASE_URL = "https://api.github.com"

    synchronizer.client.iter_issue_comment_pages.return_value = iter([
        [make_comment(1)],
        [make_comment(2)],
    ])

    synchronizer.database.upsert_comments.side_effect = [
        1,
        RuntimeError("storage failed"),
    ]

    with pytest.raises(RuntimeError, match="storage failed"):
        synchronizer.backfill_issue_comments(
            REPOSITORY_ID, TARGET_ISSUE
        )

    assert synchronizer.database.upsert_comments.call_count == 2
    assert_checkpoints_unchanged(synchronizer)


def test_targeted_comment_count_mismatch(synchronizer):
    synchronizer.client.BASE_URL = "https://api.github.com"

    synchronizer.client.iter_issue_comment_pages.return_value = iter([
        [make_comment(1)],
    ])

    synchronizer.database.upsert_comments.return_value = 0

    with pytest.raises(RuntimeError, match="Unexpected processed record count"):
        synchronizer.backfill_issue_comments(
            REPOSITORY_ID, TARGET_ISSUE
        )

    assert_checkpoints_unchanged(synchronizer)


def test_targeted_comment_lock_contention(synchronizer):
    synchronizer.client.BASE_URL = "https://api.github.com"

    synchronizer.checkpoints.resource_lock.return_value.__enter__.side_effect = (
        RuntimeError("lock busy")
    )

    with pytest.raises(RuntimeError, match="lock busy"):
        synchronizer.backfill_issue_comments(
            REPOSITORY_ID, TARGET_ISSUE
        )

    synchronizer.client.iter_issue_comment_pages.assert_not_called()
    synchronizer.database.upsert_comments.assert_not_called()

    assert_checkpoints_unchanged(synchronizer)


def test_targeted_comment_lock_covers_entire_operation(synchronizer):
    from contextlib import contextmanager

    synchronizer.client.BASE_URL = "https://api.github.com"
    events = []

    @contextmanager
    def lock(repository_id, resource_type):
        assert repository_id == REPOSITORY_ID
        assert resource_type == "comments"

        events.append("acquire")

        try:
            yield
        finally:
            events.append("release")

    def retrieve(issue_number):
        assert issue_number == TARGET_ISSUE

        events.append("retrieve")
        yield [make_comment(1)]

        events.append("retrieve")
        yield [make_comment(2)]

    def store(repository_id, records):
        events.append("store")
        return len(records)

    synchronizer.checkpoints.resource_lock.side_effect = lock
    synchronizer.client.iter_issue_comment_pages.side_effect = retrieve
    synchronizer.database.upsert_comments.side_effect = store

    synchronizer.backfill_issue_comments(
        REPOSITORY_ID, TARGET_ISSUE
    )

    assert events == [
        "acquire",
        "retrieve",
        "store",
        "retrieve",
        "store",
        "release",
    ]

    assert_checkpoints_unchanged(synchronizer)