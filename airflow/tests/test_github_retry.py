
from unittest.mock import Mock, patch

import pytest
import requests

from include.repository_intelligence.github_client import (
    GitHubClient,
)


MODULE = "include.repository_intelligence.github_client"


@pytest.fixture
def client():
    return GitHubClient("apache/airflow")


def make_response(status, headers=None, body=""):
    response = requests.Response()
    response.status_code = status
    response.headers.update(headers or {})
    response._content = body.encode()
    response._content_consumed = True
    response.url = "https://api.github.com/test"

    return response


def test_successful_request(client):
    client.session.get = Mock(
        return_value=make_response(200)
    )

    response = client._get_response("test")

    assert response.status_code == 200
    assert client.session.get.call_count == 1


def test_server_error_retry(client):
    client.session.get = Mock(
        side_effect=[
            make_response(503),
            make_response(200),
        ]
    )

    with patch(f"{MODULE}.time.sleep") as sleep:
        response = client._get_response("test")

    assert response.status_code == 200
    assert client.session.get.call_count == 2
    sleep.assert_called_once()


def test_rate_limit_retry(client):
    client.session.get = Mock(
        side_effect=[
            make_response(
                429,
                headers={"Retry-After": "10"},
            ),
            make_response(200),
        ]
    )

    with patch(f"{MODULE}.time.sleep") as sleep:
        response = client._get_response("test")

    assert response.status_code == 200
    assert client.session.get.call_count == 2
    sleep.assert_called_once_with(10)


def test_primary_rate_limit(client):
    client.session.get = Mock(
        side_effect=[
            make_response(
                403,
                headers={
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": "1030",
                },
            ),
            make_response(200),
        ]
    )

    with patch(f"{MODULE}.time.time", return_value=1000):
        with patch(f"{MODULE}.time.sleep") as sleep:
            response = client._get_response("test")

    assert response.status_code == 200
    sleep.assert_called_once_with(31)


def test_secondary_rate_limit(client):
    client.session.get = Mock(
        side_effect=[
            make_response(
                403,
                body="Secondary rate limit exceeded",
            ),
            make_response(200),
        ]
    )

    with patch(f"{MODULE}.time.sleep") as sleep:
        response = client._get_response("test")

    assert response.status_code == 200
    sleep.assert_called_once_with(60)


def test_permission_error_no_retry(client):
    client.session.get = Mock(
        return_value=make_response(403)
    )

    with patch(f"{MODULE}.time.sleep") as sleep:
        with pytest.raises(requests.HTTPError):
            client._get_response("test")

    assert client.session.get.call_count == 1
    sleep.assert_not_called()


def test_network_timeout_retry(client):
    client.session.get = Mock(
        side_effect=[
            requests.exceptions.Timeout(),
            make_response(200),
        ]
    )

    with patch(f"{MODULE}.time.sleep") as sleep:
        response = client._get_response("test")

    assert response.status_code == 200
    assert client.session.get.call_count == 2
    sleep.assert_called_once()


def test_retry_exhaustion(client):
    client.session.get = Mock(
        return_value=make_response(503)
    )

    with patch(f"{MODULE}.time.sleep") as sleep:
        with pytest.raises(requests.HTTPError):
            client._get_response("test")

    assert (
        client.session.get.call_count
        == client.MAX_RETRIES + 1
    )

    assert sleep.call_count == client.MAX_RETRIES


def test_excessive_rate_limit_wait(client):
    client.session.get = Mock(
        return_value=make_response(
            429,
            headers={"Retry-After": "7200"},
        )
    )

    with patch(f"{MODULE}.time.sleep") as sleep:
        with pytest.raises(requests.HTTPError):
            client._get_response("test")

    assert client.session.get.call_count == 1
    sleep.assert_not_called()
