"""Read the existing analytical SQL and published retrieval snapshots."""
from contextlib import closing
import json
from pathlib import Path
import re

import pandas as pd
import psycopg2
import streamlit as st

from include.repository_intelligence.retrieval_database import RetrievalDatabase
from include.repository_intelligence.retrieval_search import search

SQL = Path("/project/include/repository_intelligence/sql")


def connect():
    settings = json.loads(Path("/dev/shm/db.json").read_text())
    return psycopg2.connect(**settings, connect_timeout=5, application_name="ri-dashboard",
                            options="-c default_transaction_read_only=on -c statement_timeout=30000")


def frame(cursor, statement):
    cursor.execute(statement)
    return pd.DataFrame.from_records(cursor.fetchall(), columns=[c.name for c in cursor.description],
                                     coerce_float=True)


@st.cache_data(ttl=300, show_spinner=False)
def health():
    sql = (SQL / "repository_health.sql").read_text(encoding="utf-8")
    # Reuse the numbered baseline statements without executing unrelated reports.
    sections = re.split(r"^-- (\d+)\. ", sql, flags=re.M)
    queries = dict(zip(sections[1::2], sections[2::2]))
    with closing(connect()) as conn, conn.cursor() as cur:
        totals = frame(cur, """
            SELECT count(*) AS issues, count(*) FILTER (WHERE state='open') AS open_issues,
                   (SELECT count(*) FROM public.pull_requests) AS prs,
                   (SELECT count(*) FROM analytics.documentation_activity
                    WHERE resource_type='pull_request') AS docs
            FROM analytics.issue_lifecycle
        """).iloc[0]
        results = [frame(cur, "SELECT " + queries[n].split("SELECT", 1)[1].split(";", 1)[0])
                   for n in ("1", "3", "5", "7", "8", "12")]
    return totals, *results


@st.cache_data(ttl=300, show_spinner=False)
def families():
    sql = (SQL / "recurring_problem_analysis.sql").read_text(encoding="utf-8")
    # Section 6.1 is the authoritative manually reviewed issue membership.
    cohort = re.search(r"WITH investigation_groups AS \(.*?^\)", sql, re.M | re.S).group()
    with closing(connect()) as conn, conn.cursor() as cur:
        return frame(cur, cohort + """
            SELECT g.problem_name, s.issue_number, s.title, s.state, s.html_url,
                   coalesce(v.normalized_version, v.reported_version, 'Unknown') AS version,
                   ARRAY(SELECT DISTINCT e.exception_type FROM analytics.normalized_exceptions e
                         WHERE e.repository_id=s.repository_id AND e.issue_id=s.issue_id
                         ORDER BY 1) AS exceptions
            FROM investigation_groups g
            JOIN analytics.issue_summary s USING (issue_number)
            LEFT JOIN analytics.issue_versions v USING (repository_id,issue_id,issue_number)
            WHERE s.repository_id=33884891
            ORDER BY g.problem_name, s.issue_number DESC
        """)


def releases():
    with closing(connect()) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT version FROM retrieval_current_publication
            WHERE package='apache-airflow' AND generation_id IS NOT NULL
            ORDER BY string_to_array(version, '.')::int[] DESC
        """)
        return [row[0] for row in cur]


def lookup(query, version, source_type, limit):
    return search(RetrievalDatabase(connect), query, version=version, source_type=source_type, limit=limit)


def github_evidence(numbers, comments):
    """Fetch only records belonging to the selected Airflow investigation."""
    with closing(connect()) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT issue_number, title, body, html_url FROM analytics.issue_summary
            WHERE repository_id=33884891 AND issue_number=ANY(%s)
        """, (numbers,))
        issues = {n: (title, body, url) for n, title, body, url in cur}
        cur.execute("""
            SELECT id, issue_number, body, html_url FROM public.comments
            WHERE repository_id=33884891 AND issue_number=ANY(%s) AND id=ANY(%s)
        """, (numbers, comments))
        return issues, {i: (n, body, url) for i, n, body, url in cur}
