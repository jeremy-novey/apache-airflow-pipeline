# Repository Intelligence Pipeline — Architecture

## 1. System overview

The Repository Intelligence Pipeline transforms open-source repository
activity and published technical documentation into structured,
reproducible engineering and documentation insights.

Apache Airflow (`apache/airflow`) is the initial target repository.

The platform uses local infrastructure and separates acquisition,
persistence, analysis, retrieval, and presentation responsibilities.

## 2. High-level architecture

```mermaid
flowchart TD
    GH[GitHub API] --> GA[Repository acquisition]
    AD[Published Airflow documentation] --> DA[Documentation acquisition]

    GA --> PG[(PostgreSQL)]
    DA --> PG

    AF[Airflow orchestration] --> GA
    AF --> DA

    PG --> AL[Analytical data layer]
    PG --> DR[Documentation retrieval - planned]

    AL --> RP[Recurring problem analysis]
    RP --> GM[Documentation gap matching - planned]
    DR --> GM

    GM --> GV[Gap validation - planned]
    GV --> PR[Prioritization - planned]

    AL --> AR[Analytical reports]
    PR --> AR

    AR --> MT[Mintlify presentation - planned]
```

Repository acquisition, documentation acquisition, persistent storage,
and recurring problem analysis are implemented.

Searchable documentation retrieval, gap matching, gap validation,
prioritization, automated reporting, and portfolio presentation are
subsequent development phases.

## 3. Architectural principles

### 3.1 Evidence preservation

Preserve original source content and identifiers whenever practical.

Analytical conclusions should remain traceable to:

- GitHub issues.
- Pull requests.
- Comments.
- Repository metadata.
- Documentation versions.
- Documentation revisions.
- OpenAPI specifications.
- Reproducible analytical queries.

Derived representations must not replace their original evidence.

### 3.2 Separation of responsibilities

Maintain distinct components for:

- External API communication.
- Documentation acquisition.
- Database persistence.
- Synchronization coordination.
- Workflow orchestration.
- Analytical transformations.
- Information retrieval.
- Report generation.
- Presentation.

Airflow DAGs should coordinate work rather than contain extensive
application or analytical logic.

### 3.3 Incremental development

Implement the simplest architecture that satisfies the current
requirements.

Introduce additional infrastructure only when existing components
cannot adequately satisfy demonstrated requirements.

Evaluate deterministic methods before introducing probabilistic
or model-dependent approaches.

### 3.4 Reproducibility

Preserve:

- Analytical queries.
- Source identifiers.
- Acquisition timestamps.
- Version identities.
- Content hashes.
- Validation results.
- Architectural decisions.
- Known limitations.

Historical measurements must remain distinguishable from current
system state.

### 3.5 Operational reliability

Design for:

- Interrupted execution.
- Transient external service failures.
- Duplicate processing.
- Incremental synchronization.
- Transactional consistency.
- Explicit failure reporting.
- Recovery without unnecessary data loss.

## 4. Repository organization

```text
mintlify/
├── AGENTS.md
├── README.md
├── airflow/
│   ├── dags/
│   ├── include/
│   │   └── repository_intelligence/
│   │       ├── __init__.py
│   │       ├── checkpoints.py
│   │       ├── database.py
│   │       ├── github_client.py
│   │       ├── synchronizer.py
│   │       ├── documentation_client.py
│   │       ├── documentation_database.py
│   │       ├── documentation_synchronizer.py
│   │       └── sql/
│   └── requirements.txt
├── docs/
└── repository-intelligence/
    ├── README.md
    ├── ROADMAP.md
    ├── ARCHITECTURE.md
    ├── HANDOFF.md
    ├── reports/
    └── scripts/
```

This is a selective representation of the repository rather than
an exhaustive directory listing.

The repository also contains the independent Space Weather Pipeline.

Repository Intelligence application code resides within the Airflow
project because it executes through the existing Airflow environment.

Project-specific reports, supporting scripts, and architectural
documentation reside under `repository-intelligence/`.

Public-facing portfolio content will reside within a separate
Repository Intelligence section of the Mintlify site.

## 5. Runtime infrastructure

### 5.1 Technology stack

| Technology | Responsibility |
|---|---|
| Python | Application and acquisition logic |
| Apache Airflow 3 | Workflow orchestration |
| Astro CLI | Local Airflow development environment |
| Docker | Containerized runtime infrastructure |
| PostgreSQL 16 | Repository and documentation data |
| PostgreSQL 15 | Airflow metadata in the observed local environment |
| Git | Source control |
| Visual Studio Code | Development environment |
| Mintlify | Portfolio documentation and presentation |
| Requests | HTTP communication |
| Beautiful Soup | HTML parsing and extraction |
| PyYAML | OpenAPI specification parsing |

### 5.2 Database separation

The Repository Intelligence Pipeline uses a dedicated PostgreSQL
database named `repository_intelligence`.

The database is hosted within the existing application PostgreSQL
container shared with the Space Weather project.

The Airflow metadata database is separate from application data.

Logical database separation prevents repository intelligence data
from being mixed with Space Weather observations.

Physical infrastructure remains shared to reduce local resource
requirements and operational complexity.

### 5.3 Infrastructure constraints

The platform currently requires no:

- Hosted vector database.
- External embedding service.
- External language model API.
- Paid cloud infrastructure.
- Browser automation service.
- Dedicated search engine.

These components may be evaluated later if measurable requirements
justify their introduction.

## 6. Repository acquisition subsystem

### 6.1 Source

The initial repository is:

    apache/airflow

GitHub repository ID:

    33884891

Use the repository identifier rather than relying exclusively on
the mutable repository name when associating stored records.

### 6.2 Application components

| Component | Responsibility |
|---|---|
| `github_client.py` | GitHub API communication |
| `database.py` | Repository data persistence |
| `checkpoints.py` | Synchronization checkpoint management |
| `synchronizer.py` | Repository synchronization coordination |

Airflow orchestrates execution of the synchronization components.

### 6.3 Source data entities

| Table | Responsibility |
|---|---|
| `repositories` | Repository identity and metadata |
| `issues` | GitHub issue records |
| `pull_requests` | GitHub pull request records |
| `comments` | Associated discussion records |
| `sync_checkpoints` | Synchronization progress and coverage |

Consult the implemented database schema for exact column definitions,
constraints, and relationships.

### 6.4 Synchronization strategy

The repository synchronization pipeline uses incremental acquisition
and persistent checkpoints.

The initial analytical coverage window began on December 10, 2025,
representing approximately one year of repository activity at the
time of initialization.

The synchronization pipeline is configured for hourly execution.

Incremental synchronization reduces unnecessary API requests and
avoids repeatedly acquiring the entire repository history.

The synchronization checkpoint represents acquisition progress,
not proof that every historical repository event is available.

Inspect current checkpoint records before making claims about
data freshness or coverage.

## 7. Analytical data layer

### 7.1 Purpose

The analytical data layer transforms acquired repository records into
reusable structures for investigation and reporting.

Analytical logic is maintained primarily in PostgreSQL rather than
embedded independently within individual reports.

### 7.2 Analytical domains

The implemented analytical layer supports:

- Repository health.
- Issue activity.
- Pull request activity.
- Exception analysis.
- Version analysis.
- Recurring problem analysis.

Thirteen analytical views were established during the initial
analytical data layer milestone.

Inspect the current database catalog and SQL definitions before
assuming the view count or available columns remain unchanged.

### 7.3 Analytical SQL

Analytical SQL is maintained under:

    airflow/include/repository_intelligence/sql/

Relevant analytical files include:

- `exception_analytics.sql`
- `problem_analytics.sql`
- `recurring_problem_analysis.sql`
- `version_analytics.sql`

Preserve useful analytical queries rather than treating them as
disposable investigation artifacts.

### 7.4 Historical analytical reports

Detailed findings are maintained in:

- `reports/analytical-data-layer.md`
- `reports/repository-health.md`
- `reports/recurring-problems.md`

These reports contain historical measurements, investigation
methodology, source evidence, and analytical limitations.

Do not replace their historical observations with current measurements
without explicitly distinguishing the two.

### 7.5 Recurring problem families

The initial detailed investigation identified five problem families:

| Problem family | Analyzed issues |
|---|---:|
| Missing log hostname | 8 |
| Transaction reconnection and PendingRollbackError | 7 |
| Serialization and downgrade problems | 3 |
| Execution timeout behavior | 13 |
| DAG version inflation | 3 |
| Total | 34 |

The investigation included 314 associated comments.

These families form an initial evidence set for evaluating
documentation retrieval and gap detection.

They are not an exhaustive inventory of Airflow defects.

Use the recurring problem report and original database records
for exact issue identifiers and supporting evidence.

## 8. Documentation acquisition subsystem

### 8.1 Source selection

The primary source is published Apache Airflow documentation:

    https://airflow.apache.org/docs/apache-airflow/

Published documentation is preferred over repository source files
because it represents the rendered information available to users
of released software.

Source files remain useful supplemental evidence when necessary.

### 8.2 Version identity

A documentation version is identified by:

    package + explicit release version

A document is identified by:

    documentation version + document path

The mutable `stable` alias is resolved before document acquisition.

Explicit release identity is preserved throughout acquisition,
persistence, retrieval, and subsequent analytical use.

Provider packages have independent release identities and must
not be assumed to share the core Airflow version.

### 8.3 Manifest discovery

The documentation client retrieves the Sphinx search index:

    /docs/{package}/{version}/searchindex.js

The search index provides the expected document manifest.

The manifest establishes a measurable acquisition boundary.

Complete manifest coverage does not establish coverage of every
resource available on the documentation website.

### 8.4 Application components

| Component | Responsibility |
|---|---|
| `documentation_client.py` | HTTP acquisition, discovery, extraction, validation, and hashing |
| `documentation_database.py` | Transactional persistence, revision tracking, acquisition lifecycle, locking, and recovery |
| `documentation_synchronizer.py` | Acquisition coordination |
| `repository_intelligence_documentation.py` | Airflow DAG orchestration |

### 8.5 Client responsibilities

`DocumentationClient` provides capabilities for:

- Stable-version resolution.
- Explicit-version manifest retrieval.
- Manifest validation.
- Document iteration.
- HTML retrieval.
- Primary content extraction.
- Preliminary plain text extraction.
- OpenAPI reference discovery.
- OpenAPI YAML retrieval.
- Content hashing.
- HTTP retry and timeout handling.

The client uses a persistent HTTP session.

Requests include throttling and retry handling for transient
HTTP failures.

Unexpected redirects are rejected to protect explicit-version
acquisition boundaries.

### 8.6 HTML extraction

The primary Sphinx content selector is:

    div.body[role="main"]

The extraction process removes selected navigation and interactive
elements that are not part of the primary documentation content.

The original extracted HTML and a preliminary plain text
representation are retained.

HTML is the preferred source for subsequent structure-aware
chunking because it preserves information lost during text
flattening.

### 8.7 Dynamic API documentation

Some API reference pages render their content dynamically using
Swagger UI or Redoc.

The static HTML representation may contain little substantive
API documentation.

The acquisition client discovers the underlying OpenAPI
specification reference and retrieves the original YAML.

Specification references are constrained to the expected
documentation host and explicit release path.

OpenAPI content is preserved separately from the originating
HTML page while maintaining the association between them.

The specification format version and declared API version
are distinct from the Airflow documentation release version.

## 9. Documentation persistence model

### 9.1 Schema files

The documentation schema is maintained in:

    airflow/include/repository_intelligence/sql/documentation_schema.sql

The OpenAPI extension is maintained in:

    airflow/include/repository_intelligence/sql/documentation_openapi_schema.sql

These files define the implemented database structures and
should be consulted before modifying persistence behavior.

### 9.2 Core entities

| Table | Responsibility |
|---|---|
| `documentation_versions` | Package and explicit release identity |
| `documentation_documents` | Version-specific document identity and metadata |
| `documentation_revisions` | Historical HTML and text content |
| `documentation_acquisition_runs` | Acquisition lifecycle and progress |
| `documentation_acquisition_items` | Expected manifest and observed revisions |

### 9.3 OpenAPI entities

| Table | Responsibility |
|---|---|
| `documentation_openapi_resources` | Version-specific specification identity |
| `documentation_openapi_revisions` | Historical YAML content and specification metadata |
| `documentation_openapi_observations` | Acquisition-specific associations between pages and specifications |

### 9.4 Entity relationships

```mermaid
erDiagram
    DOCUMENTATION_VERSIONS ||--o{ DOCUMENTATION_DOCUMENTS : contains
    DOCUMENTATION_VERSIONS ||--o{ DOCUMENTATION_ACQUISITION_RUNS : has
    DOCUMENTATION_DOCUMENTS ||--o{ DOCUMENTATION_REVISIONS : has
    DOCUMENTATION_ACQUISITION_RUNS ||--o{ DOCUMENTATION_REVISIONS : discovers
    DOCUMENTATION_ACQUISITION_RUNS ||--o{ DOCUMENTATION_ACQUISITION_ITEMS : expects
    DOCUMENTATION_DOCUMENTS o|--o{ DOCUMENTATION_ACQUISITION_ITEMS : identifies
    DOCUMENTATION_REVISIONS o|--o{ DOCUMENTATION_ACQUISITION_ITEMS : observes
    DOCUMENTATION_VERSIONS ||--o{ DOCUMENTATION_OPENAPI_RESOURCES : contains
    DOCUMENTATION_OPENAPI_RESOURCES ||--o{ DOCUMENTATION_OPENAPI_REVISIONS : has
    DOCUMENTATION_ACQUISITION_RUNS ||--o{ DOCUMENTATION_OPENAPI_REVISIONS : discovers
    DOCUMENTATION_ACQUISITION_ITEMS ||--o{ DOCUMENTATION_OPENAPI_OBSERVATIONS : has
    DOCUMENTATION_OPENAPI_REVISIONS ||--o{ DOCUMENTATION_OPENAPI_OBSERVATIONS : observes
```

### 9.5 Content revision semantics

SHA-256 hashes identify the acquired content representation.

An unchanged document reuses its latest stored revision.

Changed content creates a new revision.

If content changes from A to B and subsequently returns to A,
the final observation creates another revision.

Content hashes are intentionally not globally unique.

The revision model preserves historical transitions rather than
only unique content states.

Equivalent semantics apply to OpenAPI specification revisions.

### 9.6 Acquisition snapshots

An acquisition records its expected manifest before processing
individual documents.

Each processed manifest item references the document revision
observed during that acquisition.

A successful acquisition represents complete manifest coverage.

A failed acquisition can contain valid partial observations,
but it is not a complete retrieval snapshot.

Document identity metadata is mutable. Content revision history
does not imply complete historical versioning of every metadata field.

## 10. Transactional persistence

Each document is persisted within an independent database transaction.

The transaction includes:

1. Active acquisition validation.
2. Package and version validation.
3. Manifest membership validation.
4. Document identity registration or update.
5. Content revision creation or reuse.
6. Manifest observation persistence.
7. Associated OpenAPI persistence.
8. Acquisition counter update.

Failure of any operation rolls back the complete document transaction.

Previously committed documents remain available after a later
document fails.

Duplicate processing of an already completed manifest item must
not increment acquisition counters again.

Database constraints supplement application validation.

Composite foreign keys protect relationships between document
identities, revisions, acquisition runs, and documentation versions.

Do not weaken these constraints to simplify future retrieval
implementation.

## 11. Acquisition lifecycle and concurrency

### 11.1 Lifecycle states

| State | Meaning |
|---|---|
| `running` | Acquisition initialized but not finalized |
| `success` | Complete manifest coverage verified |
| `failed` | Acquisition terminated without successful completion |

A successful acquisition requires all expected manifest items
to be processed.

The database maintains acquisition progress and error information.

### 11.2 Advisory locking

The documentation acquisition subsystem uses PostgreSQL session-level
advisory locks.

The lock identity consists of:

- Namespace: `741001`
- Documentation version ID

The acquisition lock is obtained before recovering abandoned runs
or creating a replacement acquisition.

The same PostgreSQL session is used for the acquisition lock and
all acquisition persistence operations.

Document transactions can commit without releasing the session-level
lock.

The lock is released when the owning database session closes.

A unique partial index independently prevents multiple acquisition
records from remaining active for the same documentation version.

### 11.3 Shared-session requirement

The shared-session architecture is intentional.

Using one database session for the advisory lock and unrelated
sessions for acquisition writes could permit writes to continue
after lock ownership is lost.

Do not refactor acquisition persistence to use independent
connections without reevaluating the concurrency guarantees.

### 11.4 Automatic interruption recovery

An interrupted task may leave an acquisition record marked running.

A subsequent acquisition must:

1. Obtain the version-specific advisory lock.
2. Identify abandoned running acquisitions.
3. Mark abandoned acquisitions failed.
4. Preserve previously committed observations.
5. Register a fresh acquisition manifest.
6. Process the replacement acquisition.
7. Validate complete coverage.
8. Finalize the replacement acquisition.

Recovery does not resume an abandoned manifest.

Instead, it creates a complete new snapshot and reuses unchanged
content revisions where applicable.

This design favors independently verifiable snapshots.

### 11.5 Recovery boundaries

Advisory locks are cooperative.

All acquisition writers must participate in the same locking
protocol.

A live but unresponsive process may continue holding its lock.

The system does not infer abandonment solely from elapsed time.

Do not automatically terminate database sessions or recover
acquisitions based only on their age.

### 11.6 Validated recovery behavior

The recovery mechanism was tested through actual interrupted
Airflow acquisition runs.

Observed outcomes included:

- Recovery of an abandoned run with 94 processed documents.
- Recovery of an interrupted lock-owning run with 76 processed
  documents.
- Successful replacement acquisitions processing all 240 documents.
- Reuse of all unchanged document revisions.
- Rejection of competing same-version acquisition.
- Independent locking for different release versions.

Detailed validation evidence is preserved in:

    reports/documentation-corpus.md

## 12. Documentation orchestration

The documentation acquisition DAG is:

    repository_intelligence_documentation

Its current implementation supports:

- Manual triggering.
- A parameterized list of versions.
- Stable-version resolution.
- Explicit release acquisition.
- Sequential version processing.
- One active DAG run.
- No automatic task retries.
- A two-hour task execution timeout.

Default parameters:

```json
{
  "versions": ["stable"]
}
```

Explicit release parameters:

```json
{
  "versions": ["3.4.0", "3.3.1"]
}
```

The task execution timeout applies to the entire requested
version list.

Periodic documentation acquisition is not yet configured.

Repository synchronization and documentation acquisition are
separate workflows with different freshness requirements.

## 13. Effective documentation corpus

### 13.1 Snapshot selection

The effective retrieval corpus must be constructed from the
latest successful OpenAPI-enabled acquisition for each version.

The canonical selection pattern is:

```sql
SELECT DISTINCT ON (version_id)
    id,
    version_id
FROM documentation_acquisition_runs
WHERE status = 'success'
  AND includes_openapi
ORDER BY
    version_id,
    completed_at DESC,
    id DESC;
```

Document content should be obtained through the selected
acquisition's manifest observations.

OpenAPI content should be obtained through the selected
acquisition's specification observations.

Do not select the latest revision of every document independently
and assume the resulting collection represents a complete snapshot.

### 13.2 Corpus baseline

As of December 11, 2026:

| Airflow release | Documents | OpenAPI specifications |
|---|---:|---:|
| 3.4.1 | 240 | 2 |
| 3.4.0 | 240 | 2 |
| 3.3.1 | 231 | 2 |
| 3.2.1 | 209 | 2 |
| 3.1.7 | 204 | 2 |
| 3.0.6 | 197 | 2 |
| 2.11.0 | 246 | 1 |
| 2.10.5 | 246 | 1 |
| Total | 1,813 | 14 |

All eight versions achieved complete search-index manifest coverage.

The corpus contains approximately 60 MiB of uncompressed content
and occupies approximately 24 MiB of physical PostgreSQL storage.

These measurements establish the initial retrieval development
baseline.

Use current database queries to verify subsequent corpus state.

## 14. Retrieval architecture

Status: Retrieval storage (5.5.5.6) deployed and validated.
The common extraction contract, chunk builder, and HTML extractors
through release notes (5.5.5.7.5) and OpenAPI extraction (5.5.5.7.6)
and generation construction (5.5.5.7.7) are accepted. The effective
corpus extraction audit (5.5.5.7.8) and coverage remediation
(5.5.5.7.9.2) are accepted. Eight successor generations passed the
final audit, were validated (5.5.5.7.9.3), and were published
(5.5.5.7.10). Snapshot selection reports ready for all eight releases.

A retrieval build pins one eligible acquisition and its revision membership.
It persists reusable extraction bundles independently, then assembles
membership and a build manifest atomically. Assembled generations remain
building until separate validation. Assembly policy versions participate
in generation reuse and manifest identity. Snapshot-specific viewer
exclusions preserve the original extraction evidence and require
complete associated operation membership. PostgreSQL rechecks the
exact pinned association, evidence digest, and operation coverage and
seals the generation-specific exclusion evidence with validation.
Release-scoped builder ownership uses its own advisory lock. Publication
uses the version-specific acquisition lock and compares both the latest
eligible acquisition and the expected active generation. The pointer
and initial publication timestamp commit together. A retry of the
already active candidate preserves its publication timestamps.

The [retrieval report](reports/documentation-retrieval.md) records the approved
requirements, experimental defaults, and open implementation decisions. The
following sections summarize the architectural direction.

### 14.1 Retrieval objectives

The retrieval layer should transform preserved source content into
searchable evidence units.

Each retrieved result should retain sufficient context to support
independent verification and subsequent documentation analysis.

Specialized extractors emit a common representation for narrative sections,
configuration entries, Python API symbols, and OpenAPI operations. Release
notes are narrative units with separate subject-release metadata. Logical
units identify citable evidence. Physical chunks support indexing and ranking,
with one ranked result per logical unit.

### 14.2 HTML retrieval units

Prefer structure-aware extraction from preserved HTML.

Potential retrieval boundaries include:

- Sections.
- Subsections.
- Configuration entries.
- Troubleshooting procedures.
- Generated API reference entries.
- Code examples.
- Tables.
- Admonitions.

The approved HTML design assigns ordered blocks to one logical owner
and records local passage length and final indexed text length. Shared
Python descriptions retain attribution separate from symbol-specific
evidence. See the retrieval report for traversal and subdivision rules.

Preserve heading hierarchy, section anchors, code indentation,
and meaningful table relationships where practical.

Large sections may require additional subdivision.

Small sections may require inherited context.

Avoid arbitrary fixed-length chunking without evaluating its
impact on technical retrieval quality.

### 14.3 OpenAPI retrieval units

Treat OpenAPI specifications as structured technical content.

Potential retrieval units include:

- Individual HTTP operations.
- API paths.
- Parameters.
- Request bodies.
- Responses.
- Authentication requirements.
- Component schemas.

Preserve references to the original specification revision.

Path counts and operation counts must remain distinct.

The approved design preserves authored context and emits one unit per
method and literal path. It records reference resolution independently
from bounded expansion. Preserve all reference names and pointers,
including resolved targets whose summaries exceed the expansion budget.
Use a versioned YAML resource profile and require owner review for
substantive unsupported semantics. See the retrieval report for limits,
inheritance, and fixtures.

### 14.4 Retrieval provenance

A retrieval result should be traceable to:

- Documentation package.
- Explicit release version.
- Document or specification identity.
- Original content revision.
- Acquisition snapshot.
- Source URL.
- Section anchor or API operation identity.
- Heading or structural context.

Exact provenance requirements must be finalized during
retrieval schema design.

### 14.5 Derived representation lifecycle

Retrieval units are derived from preserved source revisions.

A future implementation should support:

- Reproducible generation.
- Idempotent processing.
- Detection of changed source content.
- Identification of the extraction algorithm used.
- Rebuilding derived representations without reacquiring sources.
- Consistent exposure of complete retrieval snapshots.

Key generation by source revision and extraction algorithm version. Reuse
unchanged revision output through acquisition observations. Require coverage
accounting for successful extraction, intentional exclusions, unsupported
structures, and failures.

Coverage exceptions require explicit owner approval tied to the source
revision, locator, and algorithm version. Audit the entire effective
HTML corpus before initial retrieval publication.

Build and validate a candidate generation independently. Publish a complete
validated generation atomically, keeping the current valid generation active
during the build. If the latest eligible acquisition has no complete published
generation, report retrieval as pending for that release.

Publication compares the latest eligible acquisition and expected active
generation. Coordinate promotion with the acquisition advisory lock and
run extraction outside that lock. Record Git commit and implementation
dirty state separately from the extraction fingerprint. Retain completed
extractions, historical generations, search profiles, diagnostics, and
approved exceptions indefinitely until measured growth informs retention.

Do not discard original HTML or YAML after chunk generation.

### 14.6 Baseline search

Steps 5.5.5.8–10 use English `plainto_tsquery` and a GIN expression
index on chunk text. A single statement joins current publications to
generation members. Exact identifier equality uses the existing MD5
index with a full value recheck. Local identifiers rank above other
identifier hits, then text matches. Local slices and normalized
`ts_rank_cd` favor direct evidence. Each generation contributes at most
one passage per unit before the global limit.

Evaluate conventional linguistic search behavior against
technical documentation requirements.

Technical identifiers may require supplemental matching for:

- Exception names.
- Configuration keys.
- Environment variables.
- Python class names.
- Function names.
- API paths.
- Exact error messages.
- Punctuation-sensitive identifiers.

Preserve original identifiers. Initial exact matching is case-sensitive for
environment variables, Python symbols, configuration keys, API paths, and
operation IDs. Keep configuration group context. HTTP methods may match
case-insensitively, and literal error matching may normalize whitespace under
explicit rules.

Potential supplemental approaches include exact matching,
substring matching, alternative text search configurations,
and trigram matching.

Introduce PostgreSQL extensions only after reviewing their
availability and demonstrated usefulness.

### 14.7 Retrieval evaluation

Use representative recurring problems as the initial evaluation
dataset.

Separate development queries from held-out queries and reserve held-out
judgments for acceptance evaluation.

Record:

- Search query.
- Applicable documentation version.
- Expected relevant content.
- Retrieved results.
- Result ranking.
- Relevance judgments.
- Failure classification.
- Observed limitations.

Potential evaluation metrics include:

- Precision at k.
- Recall at k.
- Mean reciprocal rank.
- Version-filtering accuracy.
- Exact identifier retrieval success.

Metric selection should reflect the size and quality of the
available relevance judgments.

Do not report recall against an incomplete relevance dataset
as though every relevant document were known.

### 14.8 Embeddings and hybrid retrieval

Vector embeddings are not part of the current implementation.

Evaluate them only after establishing the deterministic baseline.

Any proposed embedding architecture should address:

- Demonstrated retrieval deficiencies.
- Model selection.
- Local execution feasibility.
- Storage requirements.
- Computational requirements.
- Reproducibility.
- Model versioning.
- Technical identifier performance.
- Measured improvement over the baseline.

Do not introduce a separate vector database without demonstrating
why existing PostgreSQL infrastructure is insufficient.

## 15. Initial documentation gap analysis

`dashboard/assessments.json` stores AI-assisted interpretations, issue and
comment references, release-specific queries and selected chunk IDs.
The dashboard checks those IDs against live results and flags missing
matches. Live searches do not classify gaps. Human validation is pending.

On **Analyze Evidence**, the dashboard sends the selected evidence to
native Ollama through Docker Desktop. PostgreSQL supplies the records and
ranks passages. The model only drafts an assessment. The dashboard keeps
the preliminary assessment out of the prompt and displays it alongside
the response. No model output is written back to PostgreSQL.

The client separates system instructions from untrusted JSON evidence,
disables proxies and redirects, and provides no model tools. It checks
the response structure and evidence identifiers before rendering.
These controls leave factual and causal interpretation to human review.
See [local RAG validation](reports/local-rag.md) for selection and limits.

### 15.1 Evidence model

A documentation gap assessment should connect:

1. An observed repository problem.
2. Supporting issue, comment, and pull request evidence.
3. Applicable software versions.
4. Relevant documentation evidence.
5. A specific documentation discrepancy.
6. A proposed documentation improvement.

A recurring software defect does not automatically imply
a documentation deficiency.

### 15.2 Classification

Supported analytical classifications include:

- Missing.
- Incomplete.
- Incorrect.
- Outdated.
- Discoverability.
- Clarity.
- Actionability.
- Fragmentation.
- No gap.
- Inconclusive.

Multiple deficiency classifications may apply to a problem.

### 15.3 Validation status

Maintain validation status separately from classification:

- Candidate.
- Confirmed.
- Rejected.
- Inconclusive.

A candidate gap is not a verified documentation defect.

### 15.4 Version applicability

Assess documentation against the exact affected release
when possible.

Representative historical releases can support investigation
but must not silently replace exact versions.

A merged pull request does not establish that a fix was
available in a released software version.

### 15.5 Retrieval limitations

Failure to retrieve relevant documentation can indicate:

- Inadequate search queries.
- Poor retrieval ranking.
- Inappropriate chunking.
- Missing documentation packages.
- Missing historical releases.
- Missing documentation content.

These possibilities must be distinguished before confirming
a documentation gap.

## 16. Reporting and presentation

The local Streamlit container uses read-only PostgreSQL sessions for
repository health, recurring problems, documentation search and gap
assessments. It reuses the analytical SQL and Python search interface.

### 16.1 Internal analytical reports

Internal reports preserve detailed evidence and reproducible
analytical methodology.

They may contain extensive SQL, validation output, investigation
notes, and technical limitations.

Reports reside under:

    repository-intelligence/reports/

### 16.2 Automated reporting

Future reporting workflows should derive observations from
reusable analytical structures.

Reports should identify:

- Data freshness.
- Source coverage.
- Applicable versions.
- Historical comparisons.
- Evidence confidence.
- Analytical limitations.

Human-validated findings must remain distinguishable from
automatically generated observations.

### 16.3 Portfolio presentation

Mintlify will provide the public-facing presentation layer.

Portfolio content should summarize significant technical
decisions, system capabilities, analytical findings, and
validation evidence.

The public presentation should not expose:

- Credentials.
- Private environment details.
- Unnecessary raw investigation output.
- Unsupported claims.
- Sensitive configuration information.

Keep Repository Intelligence content separate from Space
Weather content.

## 17. Architectural decision record

### ADR-001 — Reuse existing local infrastructure

Status: Accepted

Use the existing Airflow and PostgreSQL environment.

Rationale:

- Reduce infrastructure overhead.
- Avoid unnecessary operating costs.
- Demonstrate integration with an existing data platform.
- Keep the development environment reproducible.

Tradeoff:

Shared physical infrastructure introduces resource contention
and requires careful isolation between projects.

### ADR-002 — Separate application logic from orchestration

Status: Accepted

Maintain acquisition, persistence, and synchronization logic
outside Airflow DAG definitions.

Rationale:

- Improve maintainability.
- Support isolated testing.
- Reduce orchestration complexity.
- Allow application components to evolve independently.

### ADR-003 — Use published documentation as primary evidence

Status: Accepted

Acquire rendered documentation from explicit published releases.

Rationale:

Published documentation represents the user-facing experience
more directly than repository source files.

Tradeoff:

Dynamic content and generated references require specialized
extraction handling.

### ADR-004 — Preserve explicit documentation versions

Status: Accepted

Resolve mutable aliases before acquisition.

Rationale:

- Prevent version ambiguity.
- Support historical comparison.
- Preserve evidence applicability.
- Enable reproducible version-specific retrieval.

### ADR-005 — Preserve HTML and preliminary text

Status: Accepted

Store extracted HTML alongside plain text.

Rationale:

HTML preserves structural information needed for future
retrieval-oriented extraction.

Tradeoff:

Multiple representations increase storage requirements.

The observed storage footprint remains modest.

### ADR-006 — Store OpenAPI specifications separately

Status: Accepted

Acquire original OpenAPI YAML instead of relying on dynamically
rendered HTML text.

Rationale:

- Preserve structured API semantics.
- Avoid browser automation.
- Enable operation-level retrieval.
- Preserve specification revision history.

### ADR-007 — Preserve historical content transitions

Status: Accepted

Create revisions when content changes relative to the latest
stored revision.

Do not enforce global content-hash uniqueness.

Rationale:

Historical state transitions must remain observable even
when content returns to a previously observed state.

### ADR-008 — Track complete acquisition manifests

Status: Accepted

Register expected documents before acquisition.

Associate processed items with exact observed revisions.

Rationale:

- Measure coverage.
- Detect incomplete acquisition.
- Preserve complete snapshots.
- Prevent partial acquisitions from becoming authoritative.

### ADR-009 — Use document-level transactions

Status: Accepted

Commit each complete document and its associated observations
independently.

Rationale:

- Preserve completed work during interruption.
- Avoid excessively large transactions.
- Keep document and specification persistence atomic.

Tradeoff:

Failed acquisitions may contain valid partial observations.

Snapshot selection must account for acquisition status.

### ADR-010 — Use session-level advisory locks

Status: Accepted

Use version-specific PostgreSQL advisory locks and a shared
acquisition persistence session.

Rationale:

- Prevent concurrent same-version acquisition.
- Recover abandoned acquisition records safely.
- Tie write capability to the lock-owning session.

Tradeoff:

Recovery depends on release of the previous session's lock.

A live but unresponsive process requires separate operational
investigation.

### ADR-011 — Restart abandoned acquisitions

Status: Accepted

Recover abandoned acquisitions by marking them failed and
starting a fresh manifest.

Rationale:

- Preserve complete snapshot semantics.
- Simplify recovery.
- Reuse unchanged content revisions.
- Avoid mixing acquisition manifests.

Tradeoff:

Previously processed pages must be requested again.

### ADR-012 — Select complete successful snapshots for retrieval

Status: Accepted

Construct the effective corpus from the latest successful
OpenAPI-enabled acquisition for each version.

Rationale:

Prevent incomplete acquisition state from silently affecting
retrieval results.

### ADR-013 — Establish deterministic retrieval before embeddings

Status: Accepted architectural direction; implementation pending

Use PostgreSQL full-text search as the initial retrieval
baseline.

Rationale:

- Existing infrastructure.
- Inspectable ranking.
- Low operational cost.
- Reproducible evaluation.
- No external model dependency.

Tradeoff:

Conventional text search may perform poorly for semantic
similarity or punctuation-sensitive technical identifiers.

Measure these deficiencies before selecting additional
retrieval mechanisms.

### ADR-014 — Separate analytical evidence from portfolio presentation

Status: Accepted

Preserve detailed internal reports independently from
public-facing Mintlify content.

Rationale:

- Maintain reproducibility.
- Avoid overwhelming portfolio readers.
- Preserve technical investigation detail.
- Support independent presentation development.

## 18. Known technical limitations

### Acquisition

- Search-index coverage is not complete website coverage.
- Provider documentation is not yet included.
- Historical release coverage is selective.
- Explicit release URLs are not guaranteed immutable.
- Sequential acquisition does not provide an instantaneous
  publisher-side snapshot.
- OpenAPI validation is structural rather than exhaustive.
- Unexpected redirect rejection has not been independently
  tested using a controlled redirect.

### Persistence

- Historical content revisions are preserved, but every
  document metadata field is not independently versioned.
- Failed acquisitions retain partial committed observations.
- Advisory locking depends on cooperative writers.
- Live but unresponsive lock-owning sessions are not
  automatically terminated.

### Retrieval

- English full-text matching requires query terms within a single chunk.
- Some older acquisitions lack observed source URLs.
- Representative search checks are complete. Formal evaluation is deferred.
- Embedding usefulness has not yet been evaluated.

### Validation

- Extensive functional and integration validation has been
  performed.
- Several validation procedures used temporary test DAGs.
- Synthetic revision and rollback tests preceded the final
  shared-session persistence refactor.
- The final shared-session implementation was validated
  through real acquisitions and interruption recovery.
- A retained comprehensive regression suite is still needed.

### Analysis

- Repository activity is not equivalent to software usage.
- Issue frequency is not equivalent to incident frequency.
- Version references may be incomplete or ambiguous.
- Repository discussions may contain unverified assumptions.
- Documentation acquisition does not establish documentation
  correctness.

## 19. Architecture maintenance

Update this file when significant architectural decisions
are made or existing decisions are superseded.

Preserve the rationale and tradeoffs behind accepted decisions.

Distinguish:

- Implemented architecture.
- Accepted architectural direction.
- Proposed implementation details.
- Deferred capabilities.
- Superseded decisions.

Do not describe planned functionality as implemented.

Use `ROADMAP.md` for milestone status.

Use `HANDOFF.md` for immediate operational context.

Use `reports/` for detailed analytical findings and validation
evidence.
