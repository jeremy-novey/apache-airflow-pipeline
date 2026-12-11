# Repository Intelligence Pipeline — Implementation Handoff

## 1. Current checkpoint

Last updated: December 11, 2026

| Item | Value |
|---|---|
| Branch | `repository-intelligence` |
| Implementation commit | `86bdddd` |
| Completed milestone | 5.5.4 — Documentation storage and metadata |
| Next milestone | 5.5.5 — Searchable documentation retrieval |
| Next objective | Inspect corpus structure and define retrieval units |
| Target repository | `apache/airflow` |
| Repository ID | 33884891 |

The implementation working tree was clean following commit `86bdddd`.

Project context files were created after that implementation checkpoint.

Verify the current branch, working tree, runtime environment, and
database state before beginning additional work.

## 2. Required reading

Read the following files before implementation:

1. Root `AGENTS.md`
2. `repository-intelligence/README.md`
3. `repository-intelligence/ROADMAP.md`
4. `repository-intelligence/ARCHITECTURE.md`
5. This handoff file

Relevant analytical reports:

- `reports/analytical-data-layer.md`
- `reports/repository-health.md`
- `reports/recurring-problems.md`
- `reports/documentation-corpus.md`

The documentation corpus report is particularly important for
milestone 5.5.5.

Do not assume that historical report measurements describe the
current database state.

## 3. Development environment

### Local environment

- Windows 11
- PowerShell 7
- Visual Studio Code
- Python 3.14 local virtual environment
- Docker Desktop
- Astro CLI
- Apache Airflow 3
- PostgreSQL
- Git
- Mintlify

### Repository root

    C:\Users\xideapad\Documents\mintlify

### Airflow project directory

    C:\Users\xideapad\Documents\mintlify\airflow

Run Astro CLI commands from the Airflow project directory.

Run repository-wide Git commands from the repository root.

Use the existing Python virtual environment when performing local
Python validation.

The local Python environment and container Python environment
are separate. Verify dependencies in the environment where
the code will actually execute.

### Environment discovery

Inspect the environment before assuming services are available:

```powershell
git branch --show-current
git status --short
git log -1 --oneline
docker ps
```

If Docker Desktop is not running, Docker commands may fail with
a named-pipe connection error.

Start Docker Desktop and verify container availability before
attempting infrastructure recovery.

Do not remove containers or volumes as a troubleshooting shortcut.

## 4. Runtime infrastructure

The following container names were observed in the local
development environment:

| Component | Container |
|---|---|
| Application PostgreSQL | `airflow_daa7a6-space-weather-db-1` |
| Airflow scheduler | `airflow_daa7a6-scheduler-1` |
| Airflow DAG processor | `airflow_daa7a6-dag-processor-1` |

Container names may change if the Astro environment is recreated.

Discover current container names using `docker ps`.

The application PostgreSQL container is shared with the Space
Weather Pipeline.

Do not modify Space Weather databases, tables, DAGs, or application
components while implementing Repository Intelligence functionality.

## 5. Repository Intelligence database

| Setting | Value |
|---|---|
| Database | `repository_intelligence` |
| Database role | `repository_intelligence` |
| Airflow connection ID | `repository_intelligence_db` |
| Internal hostname | `space-weather-db` |
| Internal PostgreSQL port | 5432 |
| Previously observed host port | 5433 |
| PostgreSQL version | 16 |

Credentials are intentionally omitted.

Use the existing authorized Airflow connection or request the
necessary access from the repository owner.

Do not print, extract into reports, or commit credentials.

### Interactive database access

From PowerShell:

```powershell
docker exec -it airflow_daa7a6-space-weather-db-1 psql -h 127.0.0.1 -U repository_intelligence -d repository_intelligence -W
```

The command prompts for the database password.

SQL commands execute within the PostgreSQL session:

    repository_intelligence=>

Exit PostgreSQL using:

    \q

Do not execute PostgreSQL commands directly in PowerShell.

### Database inspection

Useful initial queries:

```sql
SELECT current_database(), current_user, version();
```

```sql
SELECT schemaname, tablename
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY tablename;
```

```sql
SELECT schemaname, viewname
FROM pg_views
WHERE schemaname = 'public'
ORDER BY viewname;
```

Use database catalog inspection and existing schema files to
verify actual column definitions and relationships.

Do not infer schema details solely from historical reports.

## 6. SQL development and deployment

Repository Intelligence SQL files reside under:

    airflow/include/repository_intelligence/sql/

Preserve reusable analytical queries and schema definitions
in version-controlled SQL files.

For approved SQL deployment, the existing workflow copies
the SQL file into the PostgreSQL container.

Example from the repository root:

```powershell
docker cp airflow/include/repository_intelligence/sql/example.sql airflow_daa7a6-space-weather-db-1:/tmp/example.sql
```

Execute the SQL file with error handling enabled:

```powershell
docker exec -it airflow_daa7a6-space-weather-db-1 psql -h 127.0.0.1 -U repository_intelligence -d repository_intelligence -W -v ON_ERROR_STOP=1 -f /tmp/example.sql
```

The filename above is illustrative.

Review SQL before deployment.

Use transactions for related schema changes where appropriate.

Obtain approval before destructive database changes.

Do not assume `ON_ERROR_STOP` automatically rolls back statements
that were already committed.

## 7. Airflow runtime considerations

### DAG discovery

New or modified DAGs may require time to appear in the Airflow UI.

Check DAG discovery before restarting the environment.

Example:

```powershell
docker exec airflow_daa7a6-scheduler-1 airflow dags list
```

Inspect import errors:

```powershell
docker exec airflow_daa7a6-scheduler-1 airflow dags list-import-errors
```

Verify the current container name before executing these commands.

### Airflow connection resolution

During implementation, standalone Python execution inside the
scheduler container did not reliably resolve the configured
Airflow metadata connection through `BaseHook` or `PostgresHook`.

The same connection resolved successfully during actual Airflow
task execution.

Do not interpret a standalone connection-resolution failure
as definitive evidence that the configured connection is invalid.

Use actual task execution for integration validation when necessary.

### Dependency changes

Python dependencies are maintained in:

    airflow/requirements.txt

Documentation acquisition introduced:

    beautifulsoup4>=4.13,<5
    PyYAML>=6.0,<7

The existing application also uses Requests and the Airflow
PostgreSQL provider.

Inspect the current requirements file before adding dependencies.

Ensure that appended requirements begin on separate lines.

A previous environment rebuild failed because two dependency
declarations were accidentally concatenated.

Obtain approval before introducing new dependencies.

### Environment restarts

Use Astro CLI from the Airflow project directory when an
approved restart or rebuild is necessary.

Do not restart shared infrastructure simply to accelerate
DAG discovery.

## 8. Existing repository acquisition

The GitHub acquisition subsystem is implemented and operational.

Relevant application files:

- `github_client.py`
- `database.py`
- `checkpoints.py`
- `synchronizer.py`

These reside under:

    airflow/include/repository_intelligence/

Primary source tables:

- `repositories`
- `issues`
- `pull_requests`
- `comments`
- `sync_checkpoints`

Repository synchronization is configured for hourly execution.

The initial analytical coverage boundary was December 10, 2025.

Inspect current synchronization checkpoints before making
claims about repository data freshness.

Repository synchronization does not need to be redesigned
for milestone 5.5.5.

## 9. Existing documentation acquisition

The documentation acquisition subsystem is implemented,
validated, and committed.

### Application files

    airflow/include/repository_intelligence/documentation_client.py
    airflow/include/repository_intelligence/documentation_database.py
    airflow/include/repository_intelligence/documentation_synchronizer.py

### Schema files

    airflow/include/repository_intelligence/sql/documentation_schema.sql
    airflow/include/repository_intelligence/sql/documentation_openapi_schema.sql

### DAG

    airflow/dags/repository_intelligence_documentation.py

DAG ID:

    repository_intelligence_documentation

### Report

    repository-intelligence/reports/documentation-corpus.md

The report contains detailed acquisition methodology,
validation results, recovery evidence, storage measurements,
and reproducible SQL.

### Acquisition behavior

The DAG supports manual execution with a list of versions.

Default parameters:

```json
{
  "versions": ["stable"]
}
```

Explicit version parameters:

```json
{
  "versions": ["3.4.0"]
}
```

The stable alias is resolved dynamically.

Use an explicit version when testing behavior that must apply
to a particular release.

The DAG processes requested versions sequentially.

Current settings:

- Manual scheduling.
- One active DAG run.
- No automatic task retries.
- Two-hour execution timeout for the complete acquisition task.

Documentation reacquisition is not required to begin retrieval
development unless inspection identifies a specific source deficiency.

## 10. Documentation database schema

The implemented documentation tables are:

- `documentation_versions`
- `documentation_acquisition_runs`
- `documentation_documents`
- `documentation_revisions`
- `documentation_acquisition_items`
- `documentation_openapi_resources`
- `documentation_openapi_revisions`
- `documentation_openapi_observations`

Inspect the actual schema definitions before designing
retrieval-related tables.

### Important persistence guarantees

- Explicit documentation package and version identity.
- Version-specific document identity.
- Historical content revision tracking.
- Complete expected acquisition manifests.
- Acquisition-specific revision observations.
- Atomic document and OpenAPI persistence.
- Duplicate processing prevention.
- Consistent acquisition counters.
- Version-specific advisory locking.
- Automatic recovery of abandoned acquisitions.

### Important restrictions

Do not:

- Replace the existing documentation schema unnecessarily.
- Modify original acquired HTML or YAML to simplify retrieval.
- Delete historical revisions.
- Bypass acquisition locks.
- Move acquisition writes to independent database sessions.
- Treat failed acquisitions as complete snapshots.
- Use mutable stable aliases as stored version identities.

## 11. Documentation corpus baseline

The latest successful OpenAPI-enabled acquisitions observed
on December 11, 2026 were:

| Version | Version ID | Acquisition ID | Documents | OpenAPI specs |
|---|---:|---:|---:|---:|
| 3.4.1 | 28 | 31 | 240 | 2 |
| 3.4.0 | 5 | 33 | 240 | 2 |
| 3.3.1 | 16 | 18 | 231 | 2 |
| 3.2.1 | 17 | 19 | 209 | 2 |
| 3.1.7 | 18 | 20 | 204 | 2 |
| 3.0.6 | 19 | 21 | 197 | 2 |
| 2.11.0 | 20 | 22 | 246 | 1 |
| 2.10.5 | 21 | 23 | 246 | 1 |
| Total | | | 1,813 | 14 |

All eight versions achieved complete search-index manifest coverage.

The final integrity checks identified:

- Zero missing document revisions.
- Zero empty document revisions.
- Zero missing OpenAPI revisions.
- Zero invalid OpenAPI revisions under implemented checks.

Approximate storage measurements:

- HTML: 41.7 MiB.
- Plain text: 15.5 MiB.
- OpenAPI YAML: 2.8 MiB.
- Combined uncompressed content: 60 MiB.
- Physical PostgreSQL storage: 24 MiB.

These are historical measurements.

Do not hardcode acquisition IDs, version IDs, or corpus counts
into application logic.

## 12. Effective corpus selection

This is a critical architectural requirement for retrieval.

Select the latest successful OpenAPI-enabled acquisition for
each documentation version.

```sql
WITH latest AS (
    SELECT DISTINCT ON (version_id)
        id,
        version_id
    FROM documentation_acquisition_runs
    WHERE status = 'success'
      AND includes_openapi
    ORDER BY version_id, completed_at DESC, id DESC
)
SELECT
    v.package,
    v.version,
    l.id AS acquisition_run_id,
    COUNT(i.document_id) AS documents
FROM latest l
JOIN documentation_versions v
    ON v.id = l.version_id
JOIN documentation_acquisition_items i
    ON i.acquisition_run_id = l.id
GROUP BY v.package, v.version, l.id
ORDER BY v.package, v.version;
```

Obtain HTML and plain text through the selected acquisition's
manifest observations.

Obtain OpenAPI YAML through the selected acquisition's
specification observations.

Do not construct the effective corpus by selecting the latest
revision of every document independently.

A failed acquisition may contain newer revisions that do not
belong to a complete successful snapshot.

The retrieval architecture must preserve this distinction.

## 13. Representative corpus structures

The acquired corpus includes substantially different
documentation structures.

Examples to inspect:

| Document path | Purpose |
|---|---|
| `index` | Documentation landing page |
| `core-concepts/tasks` | Conceptual documentation |
| `configurations-ref` | Large configuration reference |
| `release_notes` | Large historical release notes |
| `stable-rest-api-ref` | Dynamically rendered REST API reference |
| `core-concepts/auth-manager/simple/sam-token-api-ref` | Simple auth manager API reference |
| `_api/airflow/hooks/index` | Generated Python API documentation |

Discover additional administration, logging, troubleshooting,
and generated API documents from the stored manifest.

The initial Airflow 3.4.0 corpus exhibited substantial
variation in document length:

- Median plain text length: approximately 3,467 characters.
- Mean plain text length: approximately 10,629 characters.
- Largest plain text document: approximately 489,020 characters.
- Several generated or dynamically rendered pages contained
  fewer than 100 characters of static text.

Do not assume a single fixed chunk size will be appropriate
for every document type.

### HTML representation

Primary content was extracted using:

    div.body[role="main"]

Selected interactive and non-content elements were removed.

Preserved HTML should be inspected for:

- Section nesting.
- Heading levels.
- Element IDs.
- Definition lists.
- Configuration entry structure.
- Generated API signatures.
- Code blocks.
- Tables.
- Admonitions.
- Internal links.

### OpenAPI representation

Raw OpenAPI YAML is stored independently from HTML.

Swagger UI and Redoc references have already been resolved.

The OpenAPI corpus includes public REST API specifications
and simple auth manager specifications where applicable.

Do not treat short static API reference pages as missing
API documentation without checking their associated
OpenAPI observations.

## 14. Initial retrieval evaluation families

The previous recurring problem analysis identified:

| Family | Issue count |
|---|---:|
| Missing log hostname | 8 |
| Transaction reconnection and PendingRollbackError | 7 |
| Serialization and downgrade problems | 3 |
| Execution timeout behavior | 13 |
| DAG version inflation | 3 |
| Total | 34 |

The investigation included 314 associated comments.

Use `reports/recurring-problems.md` and the original database
records for detailed problem evidence.

These families are useful for testing:

- Exact exception names.
- Configuration identifiers.
- Error messages.
- Conceptual search.
- Troubleshooting retrieval.
- Version-specific behavior.
- Documentation fragmentation.
- API and implementation terminology.

### Evidence verification note

The canonical execution timeout issue list is:

    55866, 57712, 61467, 62516, 64048, 67227, 69678,
    71514, 74716, 74717, 75394, 77875, 77993

One earlier exploratory version-selection query used issue
74714 instead of 74716.

Use the canonical list when constructing the evaluation dataset.

If the affected exploratory results become material to
subsequent conclusions, rerun the query with the correct
issue identifiers.

Do not assume that every problem family represents a
documentation gap.

## 15. Immediate next milestone

### 5.5.5 — Searchable documentation retrieval

Begin with investigation and architectural design.

Do not immediately create a chunking implementation,
retrieval schema, or embedding pipeline.

### Step 5.5.5.1 — Inspect representative corpus structures

The initial objective is read-only inspection.

Tasks:

1. Verify the repository branch and working tree.
2. Inspect the existing documentation schema files.
3. Verify the current documentation corpus inventory.
4. Identify representative documents across multiple releases.
5. Inspect stored HTML structure.
6. Inspect representative OpenAPI specification structure.
7. Identify meaningful retrieval boundaries.
8. Identify structural differences between document types.
9. Identify structural differences across historical releases.
10. Summarize findings and propose the next design step.

Include representative examples of:

- Conceptual documentation.
- Configuration references.
- Release notes.
- Troubleshooting or administration documentation.
- Generated Python API references.
- OpenAPI specifications.

Use targeted inspection rather than dumping entire large
documents into the agent context.

Inspect enough actual source content to support conclusions.

### Expected output

Provide a concise investigation report describing:

- Observed HTML structures.
- Heading and section anchor behavior.
- Configuration reference structure.
- Generated API reference structure.
- Code block and table handling requirements.
- OpenAPI operation structure.
- Potential chunking boundaries.
- Cross-version differences.
- Identified edge cases.
- Recommended next design objective.

Do not modify source files or database schemas during
this initial investigation without approval.

### Step 5.5.5.2 — Define retrieval units and requirements

Begin after reviewing the findings from step 5.5.5.1.

Potential retrieval units include:

- Document sections.
- Subsections.
- Configuration entries.
- Generated API reference entries.
- Troubleshooting procedures.
- Individual OpenAPI operations.
- OpenAPI component schemas.

The final design should be based on observed corpus
structures rather than generic RAG assumptions.

### Subsequent implementation

Follow the proposed sequence in `ROADMAP.md`.

Establish a deterministic PostgreSQL full-text search
baseline before introducing embeddings.

## 16. Decisions not yet made

The following decisions remain open:

- Retrieval table schema.
- Chunk identity strategy.
- Chunk generation algorithm.
- Maximum retrieval unit size.
- Minimum retrieval unit size.
- Context inheritance.
- Heading hierarchy representation.
- Table serialization.
- Code block representation.
- OpenAPI reference resolution.
- Search field weighting.
- PostgreSQL text search configuration.
- Exact identifier matching strategy.
- Search ranking strategy.
- Retrieval index maintenance.
- Retrieval snapshot publication.
- Evaluation metrics and acceptance thresholds.
- Whether embeddings provide sufficient additional value.

Do not treat candidate approaches in `ARCHITECTURE.md`
as finalized implementation contracts.

## 17. Validation expectations

For significant implementation changes:

1. Inspect existing behavior.
2. Establish expected behavior.
3. Implement focused changes.
4. Validate syntax.
5. Run relevant automated tests.
6. Validate integration behavior.
7. Independently inspect persistent database results.
8. Test relevant failure conditions.
9. Review the Git diff.
10. Preserve important findings.

Prefer retained automated tests over disposable validation
scripts when practical.

The documentation acquisition subsystem has extensive
manual and integration validation but does not yet have
a comprehensive retained regression suite.

Synthetic revision and rollback tests were performed before
the final shared-session persistence refactor.

The final refactor was validated through actual acquisition
runs, concurrent lock tests, and interruption recovery.

Do not describe the earlier synthetic tests as having been
rerun against the final implementation.

## 18. Known operational limitations

### Acquisition recovery

Advisory lock namespace:

    741001

The version-specific lock and acquisition writes share
one PostgreSQL session.

An abandoned acquisition can be recovered after its
previous session releases the lock.

A live but unresponsive session may continue holding
its lock.

Do not automatically terminate such sessions.

### Historical documentation

Only selected Airflow releases have been acquired.

Provider documentation is not yet included.

Acquire additional exact versions or provider packages
when required by specific investigations.

### Documentation completeness

Complete manifest coverage does not establish complete
website coverage.

Unindexed resources may require additional discovery.

### Retrieval

Searchable retrieval is not yet implemented.

Do not assume preliminary flattened text preserves
sufficient technical structure for effective retrieval.

### Testing

Unexpected HTTP redirect rejection is implemented but
has not been independently tested using a controlled
redirect.

Retained regression tests remain an engineering backlog item.

## 19. Handling large investigation outputs

Avoid transferring entire large issue bodies, comment
collections, HTML documents, or OpenAPI specifications
into the agent context when targeted inspection is sufficient.

When a complete artifact is required, export it to a
temporary file and inspect it directly.

For interactive PostgreSQL sessions:

```text
\o /tmp/query_output.txt
```

Execute the relevant query, then restore normal output:

```text
\o
```

Copy the export from the PostgreSQL container:

```powershell
docker cp airflow_daa7a6-space-weather-db-1:/tmp/query_output.txt .
```

Inspect the exported file.

Do not commit temporary query exports.

Remove temporary files created by the investigation when
they are no longer needed.

Preserve meaningful analytical queries in version-controlled
SQL files or reports.

## 20. Collaboration model

The repository owner is using this project to develop and
demonstrate technical expertise.

The agent should provide implementation assistance while
preserving the owner's understanding of significant
engineering decisions.

Work autonomously within an approved objective.

Pause for review when:

- Selecting a new architecture.
- Introducing dependencies.
- Changing persistent schema.
- Encountering unexpected data integrity problems.
- Completing a meaningful implementation boundary.
- Proposing destructive operations.
- Preparing a Git commit.
- Changing project scope.

Do not require confirmation after every routine command.

Do not execute an entire milestone without intermediate
architectural review.

Explain important findings and tradeoffs in clear technical
language.

## 21. Handoff maintenance

Update this file at meaningful implementation checkpoints.

Keep the following information current:

- Active branch.
- Latest implementation commit.
- Completed milestone.
- Current step.
- Immediate next objective.
- Important runtime changes.
- Newly discovered limitations.
- Unresolved defects.
- Pending validation.
- Relevant report locations.

Move durable architectural decisions into `ARCHITECTURE.md`.

Move milestone status into `ROADMAP.md`.

Move detailed analytical findings into `reports/`.

Avoid allowing this handoff to become an unbounded transcript
of previous development sessions.

A new agent session should be able to read the project
context files and continue without access to previous chats.