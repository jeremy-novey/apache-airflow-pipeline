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
inspection (5.5.5.1) and retrieval requirements and design (5.5.5.2) are
complete. Next is 5.5.5.3 — Design structure-aware document chunking.
See the [roadmap](ROADMAP.md) for milestone status and the
[retrieval report](reports/documentation-retrieval.md) for evidence and decisions.
