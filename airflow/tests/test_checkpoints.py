from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import pytest

from include.repository_intelligence.checkpoints import (
    CheckpointManager,
)


MODULE = "include.repository_intelligence.checkpoints"

STARTED_AT = datetime(
    2026, 12, 9, 14, 0,
    tzinfo=timezone.utc,
)

SINCE = STARTED_AT - timedelta(days=365)

REPOSITORY_ID = 12345
RESOURCE = "issues"


@pytest.fixture
def manager():
    with patch(f"{MODULE}.PostgresHook"):
        instance = CheckpointManager()

    instance.hook = Mock()

    return instance


def test_start_sync(manager):
    manager.hook.get_first.return_value = (
        STARTED_AT,
    )

    result = manager.start_sync(
        REPOSITORY_ID,
        RESOURCE,
    )

    assert result == STARTED_AT

    sql = manager.hook.get_first.call_args.args[0]

    assert "status = 'running'" in sql
    assert "last_synced_at =" not in sql


def test_start_missing_checkpoint(manager):
    manager.hook.get_first.return_value = None

    with pytest.raises(ValueError):
        manager.start_sync(
            REPOSITORY_ID,
            RESOURCE,
        )




def test_complete_sync(manager):
    manager.hook.get_first.return_value = (
        STARTED_AT,
    )

    result = manager.complete_sync(
        REPOSITORY_ID,
        RESOURCE,
        STARTED_AT,
        records_processed=100,
        backfill_completed=True,
        coverage_start=SINCE,
    )

    assert result == STARTED_AT

    parameters = (
        manager.hook.get_first.call_args
        .kwargs["parameters"]
    )

    assert parameters == (
        STARTED_AT,
        True,
        True,
        SINCE,
        100,
        REPOSITORY_ID,
        RESOURCE,
        STARTED_AT,
    )


def test_complete_superseded_attempt(manager):
    manager.hook.get_first.return_value = None

    with pytest.raises(RuntimeError):
        manager.complete_sync(
            REPOSITORY_ID,
            RESOURCE,
            STARTED_AT,
            records_processed=250,
        )


def test_negative_record_count(manager):
    with pytest.raises(ValueError):
        manager.complete_sync(
            REPOSITORY_ID,
            RESOURCE,
            STARTED_AT,
            records_processed=-1,
        )

    manager.hook.get_first.assert_not_called()


def test_fail_sync(manager):
    manager.hook.get_first.return_value = (
        REPOSITORY_ID,
    )

    result = manager.fail_sync(
        REPOSITORY_ID,
        RESOURCE,
        STARTED_AT,
        "Simulated API failure",
    )

    assert result is True

    sql = manager.hook.get_first.call_args.args[0]

    assert "status = 'failed'" in sql
    assert "last_synced_at =" not in sql
    assert "backfill_completed =" not in sql


def test_fail_superseded_attempt(manager):
    manager.hook.get_first.return_value = None

    result = manager.fail_sync(
        REPOSITORY_ID,
        RESOURCE,
        STARTED_AT,
        "Simulated failure",
    )

    assert result is False


def test_error_message_truncation(manager):
    manager.hook.get_first.return_value = (
        REPOSITORY_ID,
    )

    manager.fail_sync(
        REPOSITORY_ID,
        RESOURCE,
        STARTED_AT,
        "x" * 5000,
    )

    parameters = (
        manager.hook.get_first.call_args
        .kwargs["parameters"]
    )

    assert len(parameters[0]) == 2000


def test_backfill_requires_coverage_start():
    from datetime import datetime, timezone
    from unittest.mock import patch

    with patch(
        "include.repository_intelligence."
        "checkpoints.PostgresHook"
    ):
        manager = CheckpointManager()

    started_at = datetime.now(timezone.utc)

    with pytest.raises(
        ValueError,
        match="Backfill requires a coverage start",
    ):
        manager.complete_sync(
            12345,
            "issues",
            started_at,
            records_processed=100,
            backfill_completed=True,
        )

    manager.hook.get_first.assert_not_called()


def test_backfill_rejects_naive_coverage_start():
    from datetime import datetime, timezone
    from unittest.mock import patch

    with patch(
        "include.repository_intelligence."
        "checkpoints.PostgresHook"
    ):
        manager = CheckpointManager()

    started_at = datetime.now(timezone.utc)

    with pytest.raises(
        ValueError,
        match="Coverage start must be timezone-aware",
    ):
        manager.complete_sync(
            12345,
            "issues",
            started_at,
            records_processed=100,
            backfill_completed=True,
            coverage_start=datetime(2025, 12, 1),
        )

    manager.hook.get_first.assert_not_called()


def test_incremental_cannot_change_coverage_start():
    from datetime import datetime, timedelta, timezone
    from unittest.mock import patch

    with patch(
        "include.repository_intelligence."
        "checkpoints.PostgresHook"
    ):
        manager = CheckpointManager()

    started_at = datetime.now(timezone.utc)

    with pytest.raises(
        ValueError,
        match="Only backfill may set coverage start",
    ):
        manager.complete_sync(
            12345,
            "issues",
            started_at,
            records_processed=100,
            backfill_completed=False,
            coverage_start=(
                started_at - timedelta(days=365)
            ),
        )

    manager.hook.get_first.assert_not_called()


def test_backfill_rejects_invalid_coverage_range():
    from datetime import datetime, timezone
    from unittest.mock import patch

    with patch(
        "include.repository_intelligence."
        "checkpoints.PostgresHook"
    ):
        manager = CheckpointManager()

    started_at = datetime.now(timezone.utc)

    with pytest.raises(
        ValueError,
        match="Coverage start must precede",
    ):
        manager.complete_sync(
            12345,
            "issues",
            started_at,
            records_processed=100,
            backfill_completed=True,
            coverage_start=started_at,
        )

    manager.hook.get_first.assert_not_called()


@pytest.fixture
def lock_connection(manager):
    from unittest.mock import MagicMock
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (True,)
    manager.hook.get_conn.return_value = connection
    return connection, cursor


def test_resource_lock_acquired(manager, lock_connection):
    connection, cursor = lock_connection
    with manager.resource_lock(REPOSITORY_ID, RESOURCE):
        assert connection.autocommit is True
        connection.close.assert_not_called()
        sql, params = cursor.execute.call_args.args
        assert 'pg_try_advisory_lock' in sql
        assert -(2**63) <= params[0] < 2**63
    connection.close.assert_called_once()


def test_resource_lock_contention(manager, lock_connection):
    connection, cursor = lock_connection
    cursor.fetchone.return_value = (False,)
    with pytest.raises(RuntimeError, match='lock busy'):
        with manager.resource_lock(REPOSITORY_ID, RESOURCE):
            pytest.fail('Contended lock entered protected block')
    connection.close.assert_called_once()


def test_resource_lock_released_on_error(manager, lock_connection):
    connection, _ = lock_connection
    with pytest.raises(ValueError, match='simulated'):
        with manager.resource_lock(REPOSITORY_ID, RESOURCE):
            raise ValueError('simulated')
    connection.close.assert_called_once()


def test_resource_lock_query_failure(manager, lock_connection):
    connection, cursor = lock_connection
    cursor.execute.side_effect = RuntimeError('database unavailable')
    with pytest.raises(RuntimeError, match='database unavailable'):
        with manager.resource_lock(REPOSITORY_ID, RESOURCE):
            pytest.fail('Failed lock entered protected block')
    connection.close.assert_called_once()


def test_resource_lock_keys(manager, lock_connection):
    _, cursor = lock_connection
    keys = []
    for repo, resource in [(12345, 'issues'), (12345, 'issues'),
                           (12345, 'comments'), (12346, 'issues')]:
        with manager.resource_lock(repo, resource):
            keys.append(cursor.execute.call_args.args[1][0])
    assert keys[0] == keys[1]
    assert len(set(keys)) == 3


def test_resource_lock_invalid_resource(manager):
    with pytest.raises(ValueError, match='Unsupported resource'):
        with manager.resource_lock(REPOSITORY_ID, 'invalid'):
            pytest.fail('Invalid resource accepted')
    manager.hook.get_conn.assert_not_called()
