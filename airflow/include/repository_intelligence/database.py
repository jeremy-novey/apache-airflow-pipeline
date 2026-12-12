
import json
import logging
from contextlib import closing

from airflow.providers.postgres.hooks.postgres import PostgresHook

logger = logging.getLogger(__name__)


class RepositoryDatabase:
    """Manage repository intelligence database operations."""

    def __init__(
        self,
        conn_id="repository_intelligence_db",
    ):
        self.hook = PostgresHook(
            postgres_conn_id=conn_id
        )

    def upsert_repository(self, repository):
        """Insert or update repository metadata."""

        sql = """
            INSERT INTO repositories (
                id,
                full_name,
                description,
                html_url,
                default_branch,
                stars_count,
                forks_count,
                open_issues_count,
                created_at,
                updated_at,
                raw_data
            )
            VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s::jsonb
            )
            ON CONFLICT (id) DO UPDATE SET
                full_name = EXCLUDED.full_name,
                description = EXCLUDED.description,
                html_url = EXCLUDED.html_url,
                default_branch = EXCLUDED.default_branch,
                stars_count = EXCLUDED.stars_count,
                forks_count = EXCLUDED.forks_count,
                open_issues_count = EXCLUDED.open_issues_count,
                created_at = EXCLUDED.created_at,
                updated_at = EXCLUDED.updated_at,
                ingested_at = NOW(),
                raw_data = EXCLUDED.raw_data;
        """

        values = (
            repository["id"],
            repository["full_name"],
            repository.get("description"),
            repository["html_url"],
            repository.get("default_branch"),
            repository.get("stargazers_count"),
            repository.get("forks_count"),
            repository.get("open_issues_count"),
            repository.get("created_at"),
            repository.get("updated_at"),
            json.dumps(repository),
        )

        with closing(self.hook.get_conn()) as connection:
            try:
                with connection.cursor() as cursor:
                    cursor.execute(sql, values)

                connection.commit()

            except Exception:
                connection.rollback()
                raise

        logger.info(
            "Repository stored: %s",
            repository["full_name"],
        )

        return repository["id"]


    def _execute_batch(self, sql, values):
        """Execute a batch of database operations."""

        if not values:
            return 0

        with closing(self.hook.get_conn()) as connection:
            try:
                with connection.cursor() as cursor:
                    cursor.executemany(sql, values)

                connection.commit()

            except Exception:
                connection.rollback()
                raise

        return len(values)


    def upsert_issues(self, repository_id, issues):
        """Insert or update GitHub issues."""

        sql = """
            INSERT INTO issues (
                id, repository_id, number, title,
                body, state, state_reason, author,
                author_association, labels,
                comments_count, html_url,
                created_at, updated_at, closed_at,
                raw_data
            )
            VALUES (
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s::jsonb,
                %s, %s,
                %s, %s, %s,
                %s::jsonb
            )
            ON CONFLICT (id) DO UPDATE SET
                title = EXCLUDED.title,
                body = EXCLUDED.body,
                state = EXCLUDED.state,
                state_reason = EXCLUDED.state_reason,
                author = EXCLUDED.author,
                author_association = EXCLUDED.author_association,
                labels = EXCLUDED.labels,
                comments_count = EXCLUDED.comments_count,
                html_url = EXCLUDED.html_url,
                updated_at = EXCLUDED.updated_at,
                closed_at = EXCLUDED.closed_at,
                ingested_at = NOW(),
                raw_data = EXCLUDED.raw_data
            WHERE EXCLUDED.updated_at >= issues.updated_at;
        """

        values = [
            (
                issue["id"],
                repository_id,
                issue["number"],
                issue["title"],
                issue.get("body"),
                issue["state"],
                issue.get("state_reason"),
                (issue.get("user") or {}).get("login"),
                issue.get("author_association"),
                json.dumps(issue.get("labels", [])),
                issue.get("comments"),
                issue["html_url"],
                issue["created_at"],
                issue["updated_at"],
                issue.get("closed_at"),
                json.dumps(issue),
            )
            for issue in issues
        ]

        count = self._execute_batch(sql, values)

        logger.info("Issues processed: %s", count)

        return count


    def upsert_pull_requests(self, repository_id, pull_requests):
        """Insert or update GitHub pull requests."""

        sql = """
            INSERT INTO pull_requests (
                id, repository_id, number, title,
                body, state, author, author_association,
                labels, draft, base_branch, head_branch,
                html_url, created_at, updated_at,
                closed_at, merged_at, raw_data
            )
            VALUES (
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s::jsonb, %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s::jsonb
            )
            ON CONFLICT (id) DO UPDATE SET
                title = EXCLUDED.title,
                body = EXCLUDED.body,
                state = EXCLUDED.state,
                author = EXCLUDED.author,
                author_association = EXCLUDED.author_association,
                labels = EXCLUDED.labels,
                draft = EXCLUDED.draft,
                base_branch = EXCLUDED.base_branch,
                head_branch = EXCLUDED.head_branch,
                html_url = EXCLUDED.html_url,
                updated_at = EXCLUDED.updated_at,
                closed_at = EXCLUDED.closed_at,
                merged_at = EXCLUDED.merged_at,
                ingested_at = NOW(),
                raw_data = EXCLUDED.raw_data
            WHERE EXCLUDED.updated_at >= pull_requests.updated_at;
        """

        values = [
            (
                pr["id"],
                repository_id,
                pr["number"],
                pr["title"],
                pr.get("body"),
                pr["state"],
                (pr.get("user") or {}).get("login"),
                pr.get("author_association"),
                json.dumps(pr.get("labels", [])),
                pr.get("draft"),
                (pr.get("base") or {}).get("ref"),
                (pr.get("head") or {}).get("ref"),
                pr["html_url"],
                pr["created_at"],
                pr["updated_at"],
                pr.get("closed_at"),
                pr.get("merged_at"),
                json.dumps(pr),
            )
            for pr in pull_requests
        ]

        count = self._execute_batch(sql, values)

        logger.info("Pull requests processed: %s", count)

        return count


    def upsert_comments(self, repository_id, comments):
        """Insert or update GitHub discussion comments."""

        sql = """
            INSERT INTO comments (
                id, repository_id, issue_number,
                body, author, author_association,
                html_url, created_at, updated_at,
                raw_data
            )
            VALUES (
                %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s,
                %s::jsonb
            )
            ON CONFLICT (id) DO UPDATE SET
                body = EXCLUDED.body,
                author = EXCLUDED.author,
                author_association = EXCLUDED.author_association,
                html_url = EXCLUDED.html_url,
                updated_at = EXCLUDED.updated_at,
                ingested_at = NOW(),
                raw_data = EXCLUDED.raw_data
            WHERE EXCLUDED.updated_at >= comments.updated_at;
        """

        values = [
            (
                comment["id"],
                repository_id,
                int(comment["issue_url"].rsplit("/", 1)[-1]),
                comment.get("body"),
                (comment.get("user") or {}).get("login"),
                comment.get("author_association"),
                comment["html_url"],
                comment["created_at"],
                comment["updated_at"],
                json.dumps(comment),
            )
            for comment in comments
        ]

        count = self._execute_batch(sql, values)

        logger.info("Comments processed: %s", count)

        return count
