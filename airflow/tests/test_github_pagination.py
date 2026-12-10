import json
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
import requests

from include.repository_intelligence.github_client import GitHubClient


@pytest.fixture
def client():
    return GitHubClient('apache/airflow')


def make_response(items, next_url=None):
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps(items).encode()
    response._content_consumed = True
    response.url = 'https://api.github.com/test'
    if next_url:
        response.headers['Link'] = f'<{next_url}>; rel="next"'
    return response


def make_item(record_id, updated_at, is_pr=False):
    item = {'id': record_id, 'updated_at': updated_at}
    if is_pr:
        item['pull_request'] = {}
    return item


NEXT = 'https://api.github.com/test?page=2'
SINCE = datetime(2026, 12, 1, tzinfo=timezone.utc)
A = '2026-12-01T00:00:00Z'
B = '2026-12-02T00:00:00Z'
C = '2026-12-03T00:00:00Z'


def test_multiple_pages(client):
    client.session.get = Mock(side_effect=[
        make_response([{'id': 1}], NEXT), make_response([{'id': 2}])])
    assert list(client._iter_pages('test')) == [[{'id': 1}], [{'id': 2}]]
    assert client.session.get.call_count == 2


def test_lazy_page_retrieval(client):
    client.session.get = Mock(side_effect=[
        make_response([{'id': 1}], NEXT), make_response([{'id': 2}])])
    pages = client._iter_pages('test')
    assert client.session.get.call_count == 0
    assert next(pages) == [{'id': 1}]
    assert client.session.get.call_count == 1
    assert next(pages) == [{'id': 2}]
    assert client.session.get.call_count == 2
    with pytest.raises(StopIteration):
        next(pages)


def test_empty_response(client):
    client.session.get = Mock(return_value=make_response([]))
    assert list(client._iter_pages('test')) == []


def test_historical_cutoff(client):
    client.session.get = Mock(side_effect=[make_response([
        make_item(1, '2026-12-05T00:00:00Z'),
        make_item(2, '2026-11-30T00:00:00Z')], NEXT)])
    assert list(client._iter_updated_pages('test', since=SINCE)) == [[make_item(1, '2026-12-05T00:00:00Z')]]
    assert client.session.get.call_count == 1


def test_issue_filter(client):
    client.session.get = Mock(return_value=make_response([
        make_item(1, '2026-12-05T00:00:00Z'),
        make_item(2, '2026-12-04T00:00:00Z', is_pr=True)]))
    assert list(client.iter_issue_pages(SINCE)) == [[make_item(1, '2026-12-05T00:00:00Z')]]


def test_cutoff_boundary_included(client):
    client.session.get = Mock(return_value=make_response([make_item(1, A)]))
    assert list(client._iter_updated_pages('test', since=SINCE)) == [[make_item(1, A)]]


def test_naive_cutoff_rejected(client):
    client.session.get = Mock()
    with pytest.raises(ValueError):
        list(client._iter_updated_pages('test', since=datetime(2026, 12, 1)))
    client.session.get.assert_not_called()


def test_comment_full_terminal_page_restarts(client):
    client.PAGE_SIZE = 2
    client.session.get = Mock(side_effect=[
        make_response([make_item(1, A), make_item(2, B)]),
        make_response([make_item(2, B), make_item(3, B)], NEXT),
        make_response([make_item(4, C)])])
    pages = list(client.iter_comment_pages(SINCE))
    assert [x['id'] for page in pages for x in page] == [1, 2, 2, 3, 4]
    calls = client.session.get.call_args_list
    assert calls[0].kwargs['params']['direction'] == 'asc'
    assert calls[0].kwargs['params']['since'] == '2026-11-30T23:59:59+00:00'
    assert calls[1].kwargs['params']['since'] == '2026-12-01T23:59:59+00:00'
    assert calls[2].kwargs['params'] is None


def test_comment_segment_limit_restarts(client):
    client.PAGE_SIZE = 2
    client.COMMENT_SEGMENT_PAGES = 1
    client.session.get = Mock(side_effect=[
        make_response([make_item(1, A), make_item(2, B)], NEXT),
        make_response([make_item(2, B)])])
    assert len(list(client.iter_comment_pages(SINCE))) == 2
    assert client.session.get.call_args_list[1].kwargs['params']['since'] == '2026-12-01T23:59:59+00:00'


def test_comment_stalled_cursor(client):
    client.PAGE_SIZE = 2
    client.session.get = Mock(return_value=make_response([make_item(1, A), make_item(2, A)]))
    with pytest.raises(RuntimeError, match='cursor stalled'):
        list(client.iter_comment_pages(SINCE))
    assert client.session.get.call_count == 1


def test_comment_empty_dataset(client):
    client.session.get = Mock(return_value=make_response([]))
    assert list(client.iter_comment_pages(SINCE)) == []
    assert client.session.get.call_count == 1


def test_comment_short_terminal_page(client):
    client.session.get = Mock(return_value=make_response([make_item(1, A)]))
    assert list(client.iter_comment_pages(SINCE)) == [[make_item(1, A)]]
    assert client.session.get.call_count == 1


def test_comment_cutoff_filters_overlap(client):
    client.session.get = Mock(return_value=make_response([
        make_item(1, '2026-11-30T23:59:59Z'), make_item(2, A)]))
    assert list(client.iter_comment_pages(SINCE)) == [[make_item(2, A)]]


def test_comment_naive_cutoff_rejected(client):
    client.session.get = Mock()
    with pytest.raises(ValueError):
        list(client.iter_comment_pages(datetime(2026, 12, 1)))
    client.session.get.assert_not_called()


def test_comment_out_of_order_rejected(client):
    client.session.get = Mock(return_value=make_response([make_item(1, B), make_item(2, A)]))
    with pytest.raises(RuntimeError, match='not ascending'):
        list(client.iter_comment_pages(SINCE))


def test_comment_empty_page_with_next_rejected(client):
    client.session.get = Mock(return_value=make_response([], NEXT))
    with pytest.raises(RuntimeError, match='Empty comment page'):
        list(client.iter_comment_pages(SINCE))


def test_update_full_terminal_page_rejected(client):
    client.PAGE_SIZE = 2
    client.session.get = Mock(return_value=make_response([make_item(1, C), make_item(2, B)]))
    with pytest.raises(RuntimeError, match="Ambiguous full terminal page"):
        list(client.iter_pull_request_pages(SINCE))


def test_update_full_terminal_page_with_cutoff(client):
    client.PAGE_SIZE = 2
    client.session.get = Mock(return_value=make_response([make_item(1, B), make_item(2, "2026-11-30T00:00:00Z")]))
    assert list(client.iter_pull_request_pages(SINCE)) == [[make_item(1, B)]]


def test_update_empty_page_with_next_rejected(client):
    client.session.get = Mock(return_value=make_response([], NEXT))
    with pytest.raises(RuntimeError, match="Empty update page"):
        list(client.iter_issue_pages(SINCE))


def test_pull_request_order_within_page(client):
    client.session.get = Mock(return_value=make_response([make_item(1, A), make_item(2, B)]))
    with pytest.raises(RuntimeError, match="not descending"):
        list(client.iter_pull_request_pages(SINCE))


def test_issue_unordered_page_accepted(client):
    items = [make_item(1, A), make_item(2, B)]
    client.session.get = Mock(return_value=make_response(items))
    assert list(client.iter_issue_pages(SINCE)) == [items]


def test_issue_unordered_pages_continue_past_old_records(client):
    old = make_item(1, '2026-11-30T23:59:59Z')
    pr = make_item(2, C, is_pr=True)
    first = make_item(3, A)
    second = make_item(4, C)
    client.session.get = Mock(side_effect=[
        make_response([old, pr, first], NEXT),
        make_response([second]),
    ])
    assert list(client.iter_issue_pages(SINCE)) == [[first], [second]]
    assert client.session.get.call_count == 2


def test_issue_full_terminal_page_rejected(client):
    client.PAGE_SIZE = 2
    client.session.get = Mock(return_value=make_response([make_item(1, A), make_item(2, B)]))
    with pytest.raises(RuntimeError, match="Ambiguous full terminal page"):
        list(client.iter_issue_pages(SINCE))


def test_issue_repeated_link_rejected(client):
    client.session.get = Mock(return_value=make_response([make_item(1, A)], NEXT))
    with pytest.raises(RuntimeError, match="Repeated pagination link"):
        list(client.iter_issue_pages(SINCE))


def test_update_order_across_pages(client):
    client.session.get = Mock(side_effect=[make_response([make_item(1, B)], NEXT), make_response([make_item(2, C)])])
    with pytest.raises(RuntimeError, match="not descending"):
        list(client.iter_pull_request_pages(SINCE))


def test_update_repeated_link(client):
    client.session.get = Mock(return_value=make_response([make_item(1, B)], NEXT))
    with pytest.raises(RuntimeError, match="Repeated pagination link"):
        list(client.iter_pull_request_pages(SINCE))


def test_issue_query_boundary_overlap(client):
    client.session.get = Mock(return_value=make_response([make_item(1, A)]))
    assert list(client.iter_issue_pages(SINCE)) == [[make_item(1, A)]]
    assert client.session.get.call_args.kwargs["params"]["since"] == "2026-11-30T23:59:59+00:00"


def test_update_full_page_with_short_continuation(client):
    client.PAGE_SIZE = 2
    client.session.get = Mock(side_effect=[make_response([make_item(1, C), make_item(2, B)], NEXT), make_response([make_item(3, A)])])
    assert len(list(client.iter_pull_request_pages(SINCE))) == 2
def test_targeted_comment_multiple_pages(client):
    first = make_item(1, '2024-01-01T00:00:00Z')
    second = make_item(2, A)

    client.session.get = Mock(side_effect=[
        make_response([first], NEXT),
        make_response([second]),
    ])

    assert list(client.iter_issue_comment_pages(42136)) == [
        [first], [second]
    ]

    calls = client.session.get.call_args_list

    assert calls[0].args[0] == (
        'https://api.github.com/repos/apache/airflow/'
        'issues/42136/comments'
    )
    assert calls[0].kwargs['params'] == {
        'sort': 'created',
        'direction': 'asc',
        'per_page': 100,
    }
    assert calls[1].kwargs['params'] is None
    assert client.session.get.call_count == 2


@pytest.mark.parametrize(
    'issue_number',
    [0, -1, None, '42136', 1.5, True],
)
def test_targeted_comment_invalid_issue_number(
    client, issue_number
):
    client.session.get = Mock()

    with pytest.raises(ValueError, match='positive integer'):
        list(client.iter_issue_comment_pages(issue_number))

    client.session.get.assert_not_called()


def test_targeted_comment_empty_conversation(client):
    client.session.get = Mock(
        return_value=make_response([])
    )

    assert list(client.iter_issue_comment_pages(42136)) == []
    assert client.session.get.call_count == 1


def test_targeted_comment_repeated_link_rejected(client):
    client.session.get = Mock(
        return_value=make_response([make_item(1, A)], NEXT)
    )

    with pytest.raises(RuntimeError, match='Repeated pagination link'):
        list(client.iter_issue_comment_pages(42136))


def test_targeted_comment_empty_page_with_next_rejected(client):
    client.session.get = Mock(
        return_value=make_response([], NEXT)
    )

    with pytest.raises(RuntimeError, match='Empty update page'):
        list(client.iter_issue_comment_pages(42136))


def test_targeted_comment_full_terminal_page_accepted(client):
    client.PAGE_SIZE = 2

    items = [
        make_item(1, A),
        make_item(2, B),
    ]

    client.session.get = Mock(
        return_value=make_response(items)
    )

    assert list(client.iter_issue_comment_pages(42136)) == [
        items
    ]

    assert client.session.get.call_count == 1


