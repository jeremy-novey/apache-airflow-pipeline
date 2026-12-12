# Repository Intelligence Pipeline

An automated data engineering and analytics pipeline that transforms GitHub repository activity into actionable engineering and documentation intelligence.

## Objectives

- Ingest GitHub issues, pull requests, and comments.
- Maintain an incrementally synchronized repository dataset.
- Identify recurring user problems and emerging trends.
- Detect potential documentation gaps.
- Generate interactive dashboards and actionable intelligence reports.
- Enable semantic search and retrieval-augmented generation.

## Initial Data Source

- Repository: apache/airflow
- Platform: GitHub
- Interface: GitHub REST API

## Technology Stack

- Apache Airflow
- PostgreSQL
- Python
- Docker
- Streamlit
- Mintlify

## Design Principles

- Local-first execution
- Free and open-source technologies
- Containerized development
- Incremental implementation
- Reusable repository configuration
- Reproducible analytics
- Evidence-based recommendations

## Development Status

Milestone 5.5.5 — Searchable documentation retrieval is in progress. Corpus
inspection and retrieval design through 5.5.5.5 are complete, including
HTML, OpenAPI, and provenance. Retrieval storage (5.5.5.6) is deployed
and validated. The common chunk builder and HTML extractors through
release notes (5.5.5.7.5) and OpenAPI extraction (5.5.5.7.6) are accepted.
Generation construction (5.5.5.7.7) and the effective corpus audit
(5.5.5.7.8) are accepted. The coverage dispositions (5.5.5.7.9.1)
are approved. The remediation and successor comparison (5.5.5.7.9.2)
are accepted. The eight successor generations passed the final audit
and were published. Snapshot selection reports ready for all eight
releases. The local dashboard uses the accepted PostgreSQL search interface.
See the [roadmap](ROADMAP.md) for milestone status and the
[retrieval report](reports/documentation-retrieval.md) for evidence and decisions.

## Portfolio presentation

The [Mintlify overview](../docs/repository-intelligence/overview.mdx)
opens the nine-page portfolio, reviewed locally and awaiting publication.
The [asset manifest](PORTFOLIO-ASSETS.md)
records the five integrated screenshots and deferred video instructions.

## Local dashboard

With the Astro scheduler and application PostgreSQL running, start the
dashboard from the repository root in PowerShell.

```powershell
& ./repository-intelligence/dashboard/start.ps1
```

Open [localhost](http://127.0.0.1:8501). Explore **Repository Health**,
expand the reviewed GitHub evidence in **Recurring Problems**, or search
for `Task Loops` in **Documentation Search** on Airflow 3.4.1.

Open **Documentation Gaps** directly or select **View gap investigation**
on a recurring family. [Review notes](dashboard/assessments.json) preserve
the AI-assisted assessments and selected chunk IDs. All four pages passed
initial visual inspection. Human validation of the findings remains pending.
Expand the reviewed passages or rerun a query against current publications. Search results
do not change the assessments.

The launcher transfers the existing Airflow connection into container
memory. Dashboard sessions default to read-only transactions. The database
role is unchanged. Analytics cache for five minutes. Search runs live.

Run the smoke test while the dashboard is active. Stop the disposable
container when finished.

```powershell
docker exec ri-dashboard python test_dashboard.py
docker stop ri-dashboard
```

## Run local AI-assisted analysis

Install Ollama on Windows and start the desktop application. Keep the
listener on loopback. If the desktop application is inactive, run
`ollama serve` in a separate terminal. Check the installed models and
download the default model only if it is missing.

```powershell
ollama list
ollama pull qwen3:1.7b
Invoke-RestMethod http://localhost:11434/api/tags
```

With the dashboard running, verify Docker Desktop connectivity without
publishing another port.

```powershell
docker exec ri-dashboard python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/tags', timeout=5).status)"
```

In **Documentation Gaps**, select **Transaction reconnect failures** and
release **3.4.1**. Expand **Evidence supplied to the model**, then click
**Analyze Evidence**. Compare the generated findings with the stored review.
Check issue versions and configuration names against the sources before
using a claim. [Local settings](dashboard/ollama.json) control inference.
See the [evidence and timing report](reports/local-rag.md) for limitations.

Run `docker exec ri-dashboard python test_analysis.py` for the dashboard
checks without inference. Append `--live` to request one local assessment.

## Search documentation

From the Airflow project root in the scheduler container, run

```sh
python -m include.repository_intelligence.retrieval_search "Task Loops" --version 3.4.1 --limit 3
```

Omit `--version` to search across releases. Use `--source-type` with
`narrative`, `configuration`, `python_symbol` or `openapi_operation`.
Pass identifiers literally, without regex escapes.

For Python callers, supply the existing `RetrievalDatabase` instance.

```python
from include.repository_intelligence.retrieval_search import search

rows = search(db, "bulk_dag_runs", version="3.4.1", source_type="openapi_operation", limit=5)
```

On a fresh retrieval schema, run `sql/documentation_search_index.sql`
from the package directory once with autocommit enabled.
