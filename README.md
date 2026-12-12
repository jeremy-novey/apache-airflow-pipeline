# Space Weather Pipeline

An Apache Airflow 3 project that retrieves, processes, and stores
space weather observations from the National Oceanic and Atmospheric
Administration (NOAA).

The project demonstrates data orchestration, ETL development,
automated testing, continuous integration, and docs-as-code
using the Astro CLI and Mintlify.

[![Airflow Tests](https://github.com/jeremy-novey/apache-airflow-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/jeremy-novey/apache-airflow-pipeline/actions/workflows/tests.yml)

**[Read the documentation](https://jeremynovey.mintlify.site/)**

## Overview

The Space Weather Pipeline monitors geomagnetic activity using
publicly available data from NOAA's Space Weather Prediction
Center (SWPC).

The project consists of two Airflow DAGs:

- **Space weather ingestion:** Retrieves planetary K-index
  observations, validates and transforms the data, classifies
  geomagnetic storm activity, and persists observations to
  PostgreSQL.
- **Space weather monitoring:** Uses dynamic task mapping to
  retrieve multiple NOAA datasets and aggregate observation
  counts.

## Architecture

```mermaid
flowchart TD
    NOAA["NOAA SWPC API"]

    subgraph Airflow["Apache Airflow 3"]
        subgraph Ingestion["Ingestion DAG"]
            A[Extract] --> B[Validate]
            B --> C[Transform]
            C --> D[Load]
            D --> E[Summarize]
        end

        subgraph Monitoring["Monitoring DAG"]
            F[Discover endpoints]
            F --> G[Mapped fetch tasks]
            G --> H[Summarize]
        end
    end

    NOAA --> A
    NOAA --> G
    D --> DB[(PostgreSQL)]
```

## Features

- Hourly ingestion of planetary K-index observations.
- Data validation and transformation.
- Geomagnetic storm classification.
- Idempotent PostgreSQL upserts.
- Airflow connection management.
- Configurable task retries.
- Dynamic task mapping with named task instances.
- Automated unit testing and DAG import validation.
- Continuous integration using GitHub Actions.
- Published, screenshot-driven technical documentation.

## Technology stack

| Technology | Purpose |
| --- | --- |
| Apache Airflow 3 | Workflow orchestration |
| Astro CLI | Local development and testing |
| Python | Data processing and DAG development |
| Docker | Containerized development environment |
| PostgreSQL | Persistent observation storage |
| NOAA SWPC API | Space weather data |
| pytest | Automated testing |
| GitHub Actions | Continuous integration |
| Mintlify | Documentation authoring and publishing |

## Pipeline execution

### Ingestion

The ingestion DAG executes five tasks to retrieve, process,
and persist space weather observations.

![Space weather ingestion DAG](docs/images/etl-dag.png)

The pipeline uses the observation timestamp as a primary key
and PostgreSQL upserts to prevent duplicate records when
successive requests retrieve overlapping datasets.

### Monitoring

The monitoring DAG dynamically creates task instances for
three NOAA datasets:

- Planetary K-index
- Planetary K-index forecast
- Kyoto Dst index

![Dynamic task mapping](docs/images/mapped-task-instances.png)

Each mapped instance maintains its own execution state,
logs, and retry attempts.

## Getting started

### Prerequisites

- Git
- Docker
- Astro CLI

### Clone the repository

```bash
git clone https://github.com/jeremy-novey/apache-airflow-pipeline.git
cd apache-airflow-pipeline/airflow
```

### Configure the environment

For a new environment, copy `.env.example` to `.env` in the Airflow
project directory. Keep both settings private. Replace the placeholders
with a unique password for the `spaceweather` role and the same password
percent-encoded for the connection URI.

```dotenv
POSTGRES_PASSWORD=<unique-space-weather-password>
AIRFLOW_CONN_SPACE_WEATHER_DB=postgresql://spaceweather:<url-encoded-space-weather-password>@space-weather-db:5432/spaceweather
```

Never commit `.env`. For a populated PostgreSQL volume, changing
`POSTGRES_PASSWORD` alone leaves the role password unchanged. Coordinate
the database password change with updates to both settings.

The optional host script `scripts/generate_visualizations.py` connects
through `127.0.0.1:5433`. Provide the raw `POSTGRES_PASSWORD` in its
process environment. The script does not load the Airflow `.env` file.

### Start Airflow

```bash
astro dev start
```

Open the Airflow UI using the URL provided by the Astro CLI.

Trigger either DAG to begin retrieving space weather data.

For detailed configuration instructions, refer to the
[published documentation](https://jeremynovey.mintlify.site/).

## Testing

The project includes 19 custom unit tests covering data
validation, transformation, storm classification, and
boundary conditions, in addition to the existing Astro
DAG tests.

From the `airflow/` directory, validate DAG definitions:

```bash
astro dev parse
```

Execute the test suite:

```bash
astro dev pytest
```

![Successful pytest execution](docs/images/pytest-results.png)

GitHub Actions automatically validates DAG definitions and
executes the test suite when relevant changes are pushed
to the main branch or submitted through a pull request.

## Documentation

The documentation site provides implementation tutorials
with code examples, architecture diagrams, screenshots,
verification procedures, and troubleshooting guidance.

Topics include:

- Local environment setup
- DAG development
- Airflow connections
- ETL pipeline development
- Scheduling and data intervals
- Dynamic task mapping
- Automated testing
- Continuous integration

**[Explore the documentation](https://jeremynovey.mintlify.site/)**

## Repository structure

```text
.
├── .github/
│   └── workflows/
│       └── tests.yml
├── airflow/
│   ├── dags/
│   ├── include/
│   │   ├── sql/
│   │   └── space_weather.py
│   ├── tests/
│   ├── Dockerfile
│   ├── docker-compose.override.yml
│   └── requirements.txt
├── docs/
│   ├── development/
│   ├── images/
│   └── docs.json
├── .gitignore
└── README.md
```

## Project scope

This project is a technical demonstration of Airflow
orchestration and documentation engineering.

Pipeline execution occurs in a local Astro development
environment. Documentation is publicly hosted through
Mintlify, and automated testing is performed through
GitHub Actions.

The project is not intended to serve as a production
space weather forecasting or alerting system.

## Resources

- [Apache Airflow](https://airflow.apache.org/)
- [Astronomer](https://www.astronomer.io/)
- [NOAA Space Weather Prediction Center](https://www.swpc.noaa.gov/)
- [Mintlify](https://www.mintlify.com/)
- [pytest](https://docs.pytest.org/)