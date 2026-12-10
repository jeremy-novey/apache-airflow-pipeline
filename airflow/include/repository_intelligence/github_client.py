
import logging
import os

import requests

import random
import time

from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)


class GitHubClient:
    """Read repository data from the GitHub REST API."""

    BASE_URL = "https://api.github.com"

    MAX_RETRIES = 5
    BASE_RETRY_DELAY = 2
    MAX_BACKOFF = 60
    MAX_RATE_LIMIT_WAIT = 3600
    REQUEST_TIMEOUT = 30
    COMMENT_SEGMENT_PAGES = 100
    PAGE_SIZE = 100


    def _iter_updated_pages(self, endpoint, since, params=None, predicate=None):
        """Stream descending updates, failing closed on ambiguous exhaustion."""
        if since.tzinfo is None or since.utcoffset() is None:
            raise ValueError("The cutoff must be timezone-aware")
        since = since.astimezone(timezone.utc)
        previous = None
        for page in self._iter_pages(endpoint, params=params, strict=True):
            matching = []
            older_records_found = False
            for item in page:
                updated = datetime.fromisoformat(item["updated_at"].replace("Z", "+00:00"))
                if updated.utcoffset() is None:
                    raise ValueError("Update timestamp must be timezone-aware")
                if previous is not None and updated > previous:
                    raise RuntimeError("Update pagination is not descending")
                previous = updated
                if updated < since:
                    older_records_found = True
                elif predicate is None or predicate(item):
                    matching.append(item)
            if matching:
                yield matching
            if older_records_found:
                logger.info("Historical cutoff reached: %s", since.isoformat())
                return

    def iter_issue_pages(self, since):
        """Stream all server-filtered issue pages without assuming order."""
        if since.tzinfo is None or since.utcoffset() is None:
            raise ValueError("The cutoff must be timezone-aware")
        since = since.astimezone(timezone.utc)
        params = {
            "state": "all",
            "sort": "updated",
            "direction": "desc",
            "since": (since.replace(microsecond=0) - timedelta(seconds=1)).isoformat(),
        }
        for page in self._iter_pages(
            f"repos/{self.repository}/issues", params=params, strict=True
        ):
            matching = []
            for item in page:
                updated = datetime.fromisoformat(item["updated_at"].replace("Z", "+00:00"))
                if updated.utcoffset() is None:
                    raise ValueError("Update timestamp must be timezone-aware")
                if updated >= since and "pull_request" not in item:
                    matching.append(item)
            if matching:
                yield matching


    def iter_pull_request_pages(self, since):
        """Yield historical pull request batches."""

        yield from self._iter_updated_pages(
            f"repos/{self.repository}/pulls",
            since=since,
            params={
                "state": "all",
                "sort": "updated",
                "direction": "desc",
            },
        )


    def iter_issue_comment_pages(self, issue_number):
        """Stream all discussion comments for a specific issue."""

        if type(issue_number) is not int or issue_number <= 0:
            raise ValueError(
                "Issue number must be a positive integer"
            )

        yield from self._iter_pages(
            f"repos/{self.repository}/issues/{issue_number}/comments",
            params={
                "sort": "created",
                "direction": "asc",
            },
            strict=True,
            allow_full_terminal=True,
        )
        
    def iter_comment_pages(self, since):
        """Stream comments using overlapping ascending timestamp segments."""
        if since.tzinfo is None or since.utcoffset() is None:
            raise ValueError("The cutoff must be timezone-aware")
        since = since.astimezone(timezone.utc)
        cursor = since.replace(microsecond=0) - timedelta(seconds=1)
        endpoint = f"repos/{self.repository}/issues/comments"

        while True:
            params = {
                "sort": "updated",
                "direction": "asc",
                "since": cursor.isoformat(),
                "per_page": self.PAGE_SIZE,
            }
            next_url = endpoint
            latest = None
            for page_number in range(1, self.COMMENT_SEGMENT_PAGES + 1):
                response = self._get_response(next_url, params=params)
                try:
                    items = response.json()
                    next_url = response.links.get("next", {}).get("url")
                finally:
                    response.close()
                if not isinstance(items, list):
                    raise ValueError("Expected a paginated list response")
                if not items and next_url:
                    raise RuntimeError("Empty comment page with continuation")
                matching = []
                for item in items:
                    updated = datetime.fromisoformat(
                        item["updated_at"].replace("Z", "+00:00")
                    )
                    if updated.utcoffset() is None:
                        raise ValueError("Comment timestamp must be timezone-aware")
                    if latest is not None and updated < latest:
                        raise RuntimeError("Comment pagination is not ascending")
                    latest = updated
                    if updated >= since:
                        matching.append(item)
                logger.info("Comment cursor=%s page=%s records=%s",
                            cursor.isoformat(), page_number, len(items))
                if matching:
                    yield matching
                if not next_url and len(items) < self.PAGE_SIZE:
                    logger.info("Comment pagination exhausted")
                    return
                if not next_url or page_number == self.COMMENT_SEGMENT_PAGES:
                    break
                params = None

            if latest is None:
                raise RuntimeError("Comment pagination has no cursor timestamp")
            new_cursor = latest.replace(microsecond=0) - timedelta(seconds=1)
            if new_cursor <= cursor:
                raise RuntimeError("Comment pagination cursor stalled")
            cursor = new_cursor
            logger.info("Restarting comment pagination at %s", cursor.isoformat())


    def _backoff_delay(self, attempt):
        """Calculate exponential backoff with jitter."""

        delay = (
            self.BASE_RETRY_DELAY * (2 ** attempt)
            + random.uniform(0, 1)
        )

        return min(delay, self.MAX_BACKOFF)


    def _is_rate_limited(self, response):
        """Determine whether GitHub is throttling requests."""

        if response.status_code == 429:
            return True

        if response.status_code != 403:
            return False

        if response.headers.get(
            "X-RateLimit-Remaining"
        ) == "0":
            return True

        if "Retry-After" in response.headers:
            return True

        message = response.text.lower()

        return (
            "rate limit" in message
            or "abuse detection" in message
        )


    def _rate_limit_delay(self, response, attempt):
        """Calculate how long to wait before retrying."""

        delays = []

        retry_after = response.headers.get("Retry-After")

        if retry_after is not None:
            try:
                delays.append(float(retry_after))
            except ValueError:
                pass

        remaining = response.headers.get(
            "X-RateLimit-Remaining"
        )

        reset = response.headers.get(
            "X-RateLimit-Reset"
        )

        if remaining == "0" and reset is not None:
            try:
                delays.append(
                    float(reset) - time.time() + 1
                )
            except ValueError:
                pass

        if delays:
            return max(1, *delays)

        # Secondary rate limit without explicit timing.
        return 60 * (2 ** attempt)


    def __init__(self, repository="apache/airflow"):
        self.repository = repository
        self.session = requests.Session()

        self.session.headers.update({
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "repository-intelligence-pipeline",
        })

        token = os.getenv("GITHUB_TOKEN")

        if token:
            self.session.headers["Authorization"] = (
                f"Bearer {token}"
            )


    def _get_response(self, endpoint, params=None):
        """Execute a GitHub API request with retry handling."""

        if endpoint.startswith("https://api.github.com/"):
            url = endpoint
        else:
            url = (
                f"{self.BASE_URL.rstrip('/')}/"
                f"{endpoint.lstrip('/')}"
            )

        for attempt in range(self.MAX_RETRIES + 1):

            try:
                response = self.session.get(
                    url,
                    params=params,
                    timeout=self.REQUEST_TIMEOUT,
                )

            except (
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout,
            ) as error:

                if attempt == self.MAX_RETRIES:
                    raise

                delay = self._backoff_delay(attempt)

                logger.warning(
                    "Network error: %s. "
                    "Retry %s/%s in %.1f seconds",
                    type(error).__name__,
                    attempt + 1,
                    self.MAX_RETRIES,
                    delay,
                )

                time.sleep(delay)
                continue

            logger.info(
                "GitHub API: status=%s, "
                "remaining=%s, limit=%s",
                response.status_code,
                response.headers.get(
                    "X-RateLimit-Remaining"
                ),
                response.headers.get(
                    "X-RateLimit-Limit"
                ),
            )

            if self._is_rate_limited(response):

                if attempt == self.MAX_RETRIES:
                    response.raise_for_status()

                delay = self._rate_limit_delay(
                    response,
                    attempt,
                )

                if delay > self.MAX_RATE_LIMIT_WAIT:
                    logger.error(
                        "Rate-limit wait exceeds "
                        "configured maximum: %.1f seconds",
                        delay,
                    )

                    response.raise_for_status()

                logger.warning(
                    "GitHub rate limit reached. "
                    "Retry %s/%s in %.1f seconds",
                    attempt + 1,
                    self.MAX_RETRIES,
                    delay,
                )

                response.close()
                time.sleep(delay)
                continue

            if response.status_code in (
                500, 502, 503, 504
            ):

                if attempt == self.MAX_RETRIES:
                    response.raise_for_status()

                delay = self._backoff_delay(attempt)

                logger.warning(
                    "GitHub server error %s. "
                    "Retry %s/%s in %.1f seconds",
                    response.status_code,
                    attempt + 1,
                    self.MAX_RETRIES,
                    delay,
                )

                response.close()
                time.sleep(delay)
                continue

            response.raise_for_status()

            return response

        raise RuntimeError(
            "GitHub request retry attempts exhausted"
        )


    def _iter_pages(
        self,
        endpoint,
        params=None,
        strict=False,
        allow_full_terminal=False,
    ):
        """Yield individual pages of GitHub API records."""

        params = dict(params or {})
        params["per_page"] = self.PAGE_SIZE

        next_url = endpoint
        page_number = 0
        seen_urls = set()

        while next_url:
            if strict and next_url in seen_urls:
                raise RuntimeError("Repeated pagination link")

            seen_urls.add(next_url)

            response = self._get_response(
                next_url,
                params=params,
            )

            try:
                items = response.json()

                if not isinstance(items, list):
                    raise ValueError(
                        "Expected a paginated list response"
                    )

                next_url = response.links.get(
                    "next", {}
                ).get("url")

            finally:
                response.close()

            page_number += 1

            logger.info(
                "Page %s retrieved: %s records",
                page_number,
                len(items),
            )

            if strict and not items and next_url:
                raise RuntimeError(
                    "Empty update page with continuation"
                )

            if items:
                yield items

            if (
                strict
                and not allow_full_terminal
                and not next_url
                and len(items) >= self.PAGE_SIZE
            ):
                raise RuntimeError(
                    "Ambiguous full terminal page; "
                    "checkpoint not advanced"
                )

            # Subsequent links contain query parameters.
            params = None

    def _get(self, endpoint, params=None):
        """Return a decoded JSON response."""

        response = self._get_response(
            endpoint,
            params=params,
        )

        try:
            return response.json()
        finally:
            response.close()

    def get_repository(self):
        """Retrieve repository metadata."""

        return self._get(
            f"repos/{self.repository}"
        )


    def get_issues(self, limit=25):
        """Retrieve repository issues, excluding PRs."""

        return self._paginate(
            f"repos/{self.repository}/issues",
            params={
                "state": "all",
                "sort": "updated",
                "direction": "desc",
            },
            limit=limit,
            predicate=lambda item: (
                "pull_request" not in item
            ),
        )

    def get_pull_requests(self, limit=25):
        """Retrieve repository pull requests."""

        return self._paginate(
            f"repos/{self.repository}/pulls",
            params={
                "state": "all",
                "sort": "updated",
                "direction": "desc",
            },
            limit=limit,
        )


    def get_comments(self, limit=25):
        """Retrieve repository discussion comments."""

        return self._paginate(
            f"repos/{self.repository}/issues/comments",
            params={
                "sort": "updated",
                "direction": "desc",
            },
            limit=limit,
        )


    def _paginate(
        self,
        endpoint,
        params=None,
        limit=None,
        predicate=None,
    ):
        """Retrieve records across multiple API pages."""

        if limit is not None and limit <= 0:
            return []

        records = []
        page = 0

        params = dict(params or {})
        params["per_page"] = 100

        next_url = endpoint

        while next_url:
            response = self._get_response(
                next_url,
                params=params,
            )

            try:
                items = response.json()
                next_link = response.links.get("next", {}).get("url")
            finally:
                response.close()

            if not isinstance(items, list):
                raise ValueError(
                    "Expected a paginated list response"
                )

            page += 1

            if predicate is not None:
                matching = [
                    item for item in items
                    if predicate(item)
                ]
            else:
                matching = items

            records.extend(matching)

            logger.info(
                "Page %s: fetched=%s, matched=%s, total=%s",
                page,
                len(items),
                len(matching),
                len(records),
            )

            if limit is not None and len(records) >= limit:
                return records[:limit]

            next_url = next_link

            # Pagination links already contain query parameters.
            params = None

        return records
