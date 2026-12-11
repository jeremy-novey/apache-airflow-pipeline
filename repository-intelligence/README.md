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
release notes (5.5.5.7.5) are accepted. OpenAPI extraction is next.
See the [roadmap](ROADMAP.md) for milestone status and the
[retrieval report](reports/documentation-retrieval.md) for evidence and decisions.
