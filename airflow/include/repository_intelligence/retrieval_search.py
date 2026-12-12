"""Search published documentation. Run as a module from the Airflow root."""

import argparse
from pathlib import Path
from textwrap import shorten
from time import perf_counter
from urllib.parse import urldefrag

from .retrieval_database import RetrievalDatabase


SEARCH_SQL = Path(__file__).with_name("sql").joinpath("documentation_search.sql").read_text(encoding="utf-8")
SOURCE_TYPES = ("narrative", "configuration", "python_symbol", "openapi_operation")


def search(db: RetrievalDatabase, query: str, *, version=None, source_type=None,
           limit=10, package="apache-airflow") -> list[dict]:
    """Return one ranked passage per published logical unit and release."""
    query = query.strip()
    if not query:
        raise ValueError("Enter a search query")
    if type(limit) is not int or limit < 1:
        raise ValueError("Limit must be a positive integer")
    if source_type is not None and source_type not in SOURCE_TYPES:
        raise ValueError(f"Unknown source type: {source_type}")
    with db.transaction() as cursor:
        cursor.execute(SEARCH_SQL, dict(query=query, version=version, package=package,
                                        source_type=source_type, limit=limit))
        columns = [column.name for column in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    for row in rows:
        url = row["source_url"]
        if url and row["anchor"]:
            row["source_url"] = urldefrag(url).url + "#" + row["anchor"]
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    parser.add_argument("--version")
    parser.add_argument("--source-type", choices=SOURCE_TYPES)
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()

    from airflow.models.connection import Connection
    from dags.repository_intelligence_retrieval_generation import RetrievalPostgresHook

    name = "repository_intelligence_db"
    hook = RetrievalPostgresHook(postgres_conn_id=name, connection=Connection.get_connection_from_secrets(name))
    start = perf_counter()
    try:
        rows = search(RetrievalDatabase(hook.get_conn), **vars(args))
    except ValueError as error:
        parser.error(str(error))
    print(f"Results {len(rows)} in {1000 * (perf_counter() - start):.0f} ms")
    for row in rows:
        print(f"\n{row['version']} | {row['source_type']} | {row['match_type']} | {row['score']:.3f}")
        context = (row["document_title"], row["parent_section"], row["section"])
        print(" > ".join(dict.fromkeys(filter(None, context))))
        print(shorten(row["passage"], width=320))
        print(row["source_url"] or "Source URL unavailable")


if __name__ == "__main__":
    main()
