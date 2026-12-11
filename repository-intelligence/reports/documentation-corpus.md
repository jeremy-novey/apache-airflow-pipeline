# Versioned Documentation Corpus

## Executive Summary

The Repository Intelligence Pipeline includes a versioned Apache Airflow
documentation corpus designed to support evidence-based documentation gap
detection, recurring problem analysis, and documentation prioritization.

As of December 11, 2026, the corpus contains:

- 8 Apache Airflow release versions.
- 1,813 versioned documentation pages.
- 14 versioned OpenAPI specifications.
- 100% published search-index manifest coverage.
- Approximately 60 MiB of uncompressed content.
- Approximately 24 MiB of physical PostgreSQL storage.
- No missing or empty document revisions.
- No missing or invalid OpenAPI revisions under the implemented integrity checks.

The acquisition pipeline supports explicit release versions, automatic
stable-version discovery, content revision tracking, incremental persistence,
concurrent acquisition prevention, and automatic interruption recovery.

The corpus provides the foundation for searchable documentation retrieval
and subsequent comparison of documented behavior against recurring problems
identified in GitHub issues, pull requests, and comments.

## 1. Objectives

The documentation corpus is intended to answer questions such as:

- Does documentation exist for a recurring user problem?
- Does the documentation apply to the affected software version?
- Does it accurately describe expected behavior?
- Does it explain relevant configuration requirements?
- Does it provide actionable troubleshooting or recovery instructions?
- Has documentation improved across releases?
- Are recurring problems associated with missing, incomplete, outdated,
  incorrect, or difficult-to-discover documentation?

The objective is not simply to collect documentation. It is to establish
a reliable, version-aware evidence source for documentation analysis.

## 2. Documentation Gap Classification

The broader documentation gap detection methodology distinguishes between
the following potential deficiencies:

| Classification | Description |
|---|---|
| Missing | Relevant documentation does not exist. |
| Incomplete | Documentation exists but omits important information. |
| Incorrect | Documentation conflicts with verified software behavior. |
| Outdated | Documentation describes behavior that no longer applies. |
| Discoverability | Relevant information exists but is difficult to locate. |
| Clarity | Information exists but is difficult to understand. |
| Actionability | Documentation does not provide sufficient practical guidance. |
| Fragmentation | Relevant information is distributed across multiple locations without adequate connections. |
| No gap | Available documentation adequately addresses the problem. |
| Inconclusive | Available evidence is insufficient to determine adequacy. |

A problem may have multiple applicable gap classifications.

Gap classification is separate from validation status:

- Candidate
- Confirmed
- Rejected
- Inconclusive

A recurring software problem does not automatically indicate a
documentation deficiency.

## 3. Documentation Source Selection

### 3.1 Primary Source

The primary source is the published Apache Airflow documentation:

https://airflow.apache.org/docs/apache-airflow/

Published documentation was selected because it represents the information
available to users of released software.

Repository source files alone do not necessarily represent the final
documentation experience. Source files may contain unresolved directives,
substitutions, generated references, or unreleased changes.

### 3.2 Documentation Discovery

Apache Airflow publishes a Sphinx-generated search index:

    /docs/apache-airflow/{version}/searchindex.js

The search index contains structured information about published documents,
including:

- Document paths.
- Source filenames.
- Document titles.
- Search terms.
- Object references.
- Section titles.

The acquisition client parses the search index and constructs an expected
document manifest.

Manifest validation rejects:

- Empty manifests.
- Inconsistent document metadata lengths.
- Duplicate document paths.

The manifest provides a measurable acquisition boundary and enables
independent verification of document coverage.

### 3.3 Stable Version Resolution

The stable documentation alias is mutable:

    /docs/apache-airflow/stable/

The acquisition client resolves the current stable release using:

    /docs/apache-airflow/stable/_static/documentation_options.js

The resolved version is then used for all subsequent acquisition requests.

For example:

    stable -> 3.4.1

    /docs/apache-airflow/3.4.1/searchindex.js

The stable alias is used for discovery, not persistent document identity.

This prevents content acquired from different releases from being stored
under the same mutable version identifier.

During implementation, the stable release changed from 3.4.0 to 3.4.1.
The pipeline correctly discovered and acquired the new release without
overwriting the existing 3.4.0 corpus.

### 3.4 Explicit Version URLs

All acquired documents are associated with explicit release URLs.

Explicit release URLs improve reproducibility but are not assumed to be
immutable. Published documentation may receive corrections or other changes
without changing the release identifier.

Content hashing and revision tracking therefore remain necessary even when
explicit release versions are used.

### 3.5 Initial Scope

The initial corpus covers the core Apache Airflow documentation package.

Included content encompasses:

- Installation and deployment guidance.
- Core concepts.
- Configuration references.
- Administration and operations.
- Security documentation.
- Troubleshooting guidance.
- Release notes.
- Generated Python API references.
- Published REST API specifications.

Independently versioned provider documentation and development-branch
documentation are outside the initial acquisition scope.

The storage model supports multiple documentation packages so these
sources can be incorporated later.

## 4. Historical Version Selection

The initial historical corpus was selected using version information
identified during recurring problem analysis.

The strategy was to acquire:

1. The current stable release.
2. Representative releases from historically relevant version families.
3. Additional exact releases when required by specific investigations.

The representative historical releases were selected using the observed
frequency of exact version references within the analyzed problem data.

The initial baseline included seven releases:

- 3.4.0
- 3.3.1
- 3.2.1
- 3.1.7
- 3.0.6
- 2.11.0
- 2.10.5

Airflow 3.4.1 was subsequently discovered through stable-version resolution
and added to the corpus.

Representative releases provide useful historical coverage but must not
silently substitute for exact affected versions during gap validation.

If a problem requires a release that is not available in the corpus, the
exact release should be acquired when possible. Otherwise, the version
limitation must be recorded in the analytical findings.

## 5. Final Corpus Inventory

The following inventory represents the latest successful OpenAPI-enabled
acquisition for each documentation version as of December 11, 2026.

| Version | Acquisition ID | Expected pages | Processed pages | OpenAPI specifications |
|---|---:|---:|---:|---:|
| 3.4.1 | 31 | 240 | 240 | 2 |
| 3.4.0 | 33 | 240 | 240 | 2 |
| 3.3.1 | 18 | 231 | 231 | 2 |
| 3.2.1 | 19 | 209 | 209 | 2 |
| 3.1.7 | 20 | 204 | 204 | 2 |
| 3.0.6 | 21 | 197 | 197 | 2 |
| 2.11.0 | 22 | 246 | 246 | 1 |
| 2.10.5 | 23 | 246 | 246 | 1 |
| **Total** | | **1,813** | **1,813** | **14** |

All eight documentation versions achieved complete manifest coverage.

These counts represent versioned documents and specifications. Identical
content published across multiple releases is counted separately because
release-specific identity is analytically important.

The number of documents in a release should not be interpreted as a direct
measurement of documentation quality, completeness, or product complexity.

## 6. Acquisition Architecture

### 6.1 Components

| Component | Responsibility |
|---|---|
| `documentation_client.py` | Version discovery, manifest retrieval, HTML extraction, OpenAPI discovery, and content hashing. |
| `documentation_database.py` | Version registration, acquisition lifecycle, revision persistence, transactional writes, locking, and recovery. |
| `documentation_synchronizer.py` | Coordination of acquisition and persistence operations. |
| `documentation_schema.sql` | Core documentation storage schema. |
| `documentation_openapi_schema.sql` | OpenAPI resource, revision, and observation schema. |
| `repository_intelligence_documentation.py` | Airflow DAG and acquisition orchestration. |

The acquisition system operates independently of the existing GitHub
repository synchronization pipeline.

### 6.2 Acquisition Workflow

```mermaid
flowchart TD
    A[Receive requested version] --> B[Resolve stable alias if necessary]
    B --> C[Retrieve and validate manifest]
    C --> D[Register explicit version]
    D --> E[Acquire version-specific advisory lock]
    E --> F[Recover abandoned acquisitions]
    F --> G[Register acquisition and manifest]
    G --> H[Retrieve document]
    H --> I[Extract HTML and text]
    I --> J[Discover and retrieve OpenAPI content]
    J --> K[Calculate content hashes]
    K --> L[Persist document transaction]
    L --> M{More documents?}
    M -->|Yes| H
    M -->|No| N[Validate manifest coverage]
    N --> O[Complete acquisition]
    O --> P[Close session and release lock]
```

If acquisition fails, the pipeline attempts to finalize the acquisition
record as failed.

If abrupt termination prevents normal failure handling, the next
acquisition can recover the abandoned record after obtaining the
version-specific advisory lock.

### 6.3 HTTP Acquisition

The documentation client uses a persistent HTTP session with:

- An identifiable user agent.
- Request timeouts.
- Retry handling for transient HTTP failures.
- Exponential retry backoff.
- Retry-After support.
- A delay between requests.
- Explicit UTF-8 decoding.
- Rejection of unexpected HTTP redirects.

These controls reduce unnecessary request overhead, accommodate transient
failures, and protect version-specific acquisition boundaries.

The client streams documents through the acquisition process rather than
loading an entire release corpus into memory before persistence.

## 7. HTML Extraction

### 7.1 Primary Content Selection

The primary documentation content is extracted from the Sphinx content
container:

    div.body[role="main"]

The extraction process excludes navigation and selected non-content
elements, including:

- Search modal elements.
- Scripts.
- Styles.
- Buttons.
- Section permalink controls.

The extracted content is preserved in two representations:

| Representation | Purpose |
|---|---|
| HTML | Preserve document structure, headings, tables, links, code blocks, and other semantic elements. |
| Plain text | Support preliminary inspection and text-based retrieval. |

HTML is retained because plain text extraction alone loses structural
information needed for effective document chunking and citation.

### 7.2 Extraction Validation

The client rejects documents with missing or ambiguous primary content
containers unless a recognized standalone API documentation renderer
provides a supported alternative.

Empty extracted content is rejected.

Extraction was tested across historical releases and multiple document
types, including:

- Core concepts.
- Administration and logging.
- Configuration references.
- Release notes.
- Generated Python API references.
- REST API references.

### 7.3 Source Files

Sphinx source files were evaluated as an alternative acquisition source.

For example:

    _sources/core-concepts/tasks.rst.txt

Source files can provide useful supplemental information, but may contain
licensing headers, unresolved directives, substitutions, and other
elements that do not correspond directly to the published documentation.

Rendered HTML was therefore selected as the primary representation.

Source files may be retrieved separately when a specific investigation
requires them.

## 8. OpenAPI Acquisition

### 8.1 Dynamic Documentation

Some published API documentation pages contain very little static text
because their content is rendered dynamically by JavaScript.

A conventional HTML extraction process can therefore produce apparently
valid documents that contain almost none of the actual API reference.

This issue was identified during corpus validation when several API
reference pages produced unusually short extracted text.

### 8.2 Renderer Discovery

The acquisition client recognizes published OpenAPI references used by:

- Swagger UI.
- Redoc.

The client discovers specification URLs from renderer initialization
scripts and resolves relative URLs against the originating page.

Discovered URLs are validated against the expected documentation host
and explicit release path.

This approach retrieves the underlying specification without requiring
browser automation or JavaScript execution.

### 8.3 Specification Validation

Retrieved specifications are parsed as YAML and validated for:

- A valid top-level mapping.
- An OpenAPI 3.x version identifier.
- An information object.
- A nonempty paths mapping.

The original YAML is preserved alongside extracted metadata:

- Specification URL.
- Renderer.
- OpenAPI format version.
- API version.
- Specification title.
- Path count.
- Content hash.
- Retrieval timestamp.

These checks establish basic structural validity. They do not constitute
complete OpenAPI schema validation or verification of API behavior.

The API version declared inside a specification is distinct from the
Apache Airflow release version associated with its documentation.

### 8.4 Historical API Comparison

The acquired REST API specifications demonstrated changes in the number
of published API paths across releases.

| Airflow version | REST API paths |
|---|---:|
| 3.4.0 | 94 |
| 3.3.1 | 88 |
| 3.2.1 | 79 |
| 3.1.7 | 78 |
| 3.0.6 | 72 |
| 2.11.0 | 62 |
| 2.10.5 | 62 |

These measurements were collected during the initial historical
acquisition. The corresponding 3.4.1 path count was not measured for
this report.

The increase from 62 to 94 paths represents approximately 52% growth
in the number of published paths between the selected historical and
later releases.

Path counts must not be interpreted as operation counts because a single
path may support multiple HTTP methods.

The 2.10.5 and 2.11.0 REST API specifications had identical content hashes
when acquired, demonstrating that distinct release versions can publish
identical specification content.

## 9. Storage Architecture

### 9.1 Database Tables

The corpus is stored in PostgreSQL within the existing
`repository_intelligence` database.

| Table | Responsibility |
|---|---|
| `documentation_versions` | Documentation package and explicit release identity. |
| `documentation_acquisition_runs` | Acquisition lifecycle, progress, status, and errors. |
| `documentation_documents` | Version-specific document identity and metadata. |
| `documentation_revisions` | Historical HTML and text content revisions. |
| `documentation_acquisition_items` | Expected manifest entries and observed document revisions. |
| `documentation_openapi_resources` | Version-specific OpenAPI resource identity. |
| `documentation_openapi_revisions` | Historical OpenAPI YAML revisions and metadata. |
| `documentation_openapi_observations` | Associations between acquisitions, originating pages, and specification revisions. |

### 9.2 Entity Relationships

```mermaid
erDiagram
    DOCUMENTATION_VERSIONS ||--o{ DOCUMENTATION_ACQUISITION_RUNS : has
    DOCUMENTATION_VERSIONS ||--o{ DOCUMENTATION_DOCUMENTS : contains
    DOCUMENTATION_DOCUMENTS ||--o{ DOCUMENTATION_REVISIONS : has
    DOCUMENTATION_ACQUISITION_RUNS ||--o{ DOCUMENTATION_ACQUISITION_ITEMS : expects
    DOCUMENTATION_ACQUISITION_RUNS ||--o{ DOCUMENTATION_REVISIONS : discovers
    DOCUMENTATION_DOCUMENTS o|--o{ DOCUMENTATION_ACQUISITION_ITEMS : identifies
    DOCUMENTATION_REVISIONS o|--o{ DOCUMENTATION_ACQUISITION_ITEMS : observes
    DOCUMENTATION_VERSIONS ||--o{ DOCUMENTATION_OPENAPI_RESOURCES : contains
    DOCUMENTATION_OPENAPI_RESOURCES ||--o{ DOCUMENTATION_OPENAPI_REVISIONS : has
    DOCUMENTATION_ACQUISITION_RUNS ||--o{ DOCUMENTATION_OPENAPI_REVISIONS : discovers
    DOCUMENTATION_ACQUISITION_ITEMS ||--o{ DOCUMENTATION_OPENAPI_OBSERVATIONS : has
    DOCUMENTATION_OPENAPI_REVISIONS ||--o{ DOCUMENTATION_OPENAPI_OBSERVATIONS : observes
```

### 9.3 Document Identity

A document is uniquely identified by its documentation version and
document path.

This permits the same document path to exist independently across
multiple releases.

A documentation version is uniquely identified by its package and
explicit release version.

### 9.4 Revision Tracking

SHA-256 content hashes are calculated for extracted HTML and raw
OpenAPI YAML.

When acquired content matches the latest stored revision, the existing
revision is reused.

When content changes, a new revision is created.

Historical revisions are preserved.

Content hashes are intentionally not globally unique. A document may
change from state A to state B and later return to state A.

The resulting revision history must preserve all three observations
rather than incorrectly treating the final state as a duplicate of
the original historical event.

The following transitions were validated:

| Transition | Expected behavior |
|---|---|
| Initial acquisition | Create document and revision. |
| Unchanged acquisition | Reuse existing revision. |
| Changed content | Create new revision. |
| Reverted content | Create another revision with the original content hash. |
| Duplicate processing within one run | Do not increment acquisition progress twice. |

Equivalent revision behavior was validated for OpenAPI content.

### 9.5 Acquisition Snapshots

Each acquisition registers its complete expected document manifest.

Successfully processed manifest entries reference the exact document
revision observed during that acquisition.

This provides a stronger historical record than storing only the latest
document revision.

A successful acquisition represents a complete manifest snapshot.

A failed acquisition may contain valid, committed partial observations,
but it does not represent a complete documentation snapshot.

Retrieval should therefore use the latest successful OpenAPI-enabled
acquisition for each version rather than indiscriminately selecting the
latest revision of every document.

This distinction prevents partially completed acquisitions from silently
altering the effective retrieval corpus.

Document identity metadata, such as titles and source filenames, is
updated during acquisition. Historical content revisions are preserved,
but the system does not currently preserve an immutable history of every
document metadata field.

## 10. Transactional Persistence

Document persistence is performed atomically.

A document transaction includes:

1. Validation of the active acquisition.
2. Validation of document package and version.
3. Verification of manifest membership.
4. Document registration or metadata update.
5. Revision creation or reuse.
6. Manifest observation update.
7. Associated OpenAPI persistence, when applicable.
8. Acquisition progress update.

If any operation fails, the entire document transaction is rolled back.

This prevents a document from being marked as processed when its
associated content or OpenAPI specification was not successfully stored.

A deliberately invalid OpenAPI renderer was used to validate rollback
behavior. The failed transaction left no partial HTML revision, OpenAPI
revision, or specification observation.

Each successfully processed document is committed independently.

An interrupted acquisition therefore preserves previously committed
documents rather than losing the entire acquisition.

## 11. Acquisition Lifecycle

Acquisitions use the following persistent states:

| State | Description |
|---|---|
| `running` | Acquisition initialized but not finalized. |
| `success` | Complete manifest coverage verified. |
| `failed` | Acquisition terminated or recovered without successful completion. |

Acquisition counters include:

- Expected documents.
- Processed documents.
- New documents.
- New revisions.
- Unchanged documents.

Database constraints enforce counter consistency and valid lifecycle
transitions.

An acquisition cannot be marked successful until all expected manifest
entries have been processed.

The counters describe HTML document processing. OpenAPI observations
and revisions are tracked separately.

## 12. Concurrency and Interruption Recovery

### 12.1 Original Failure Condition

An early acquisition implementation relied on a persistent database
record and a unique index to prevent concurrent acquisition of the
same documentation version.

This protected against duplicate active acquisitions but introduced
a recovery problem.

If an Airflow task was abruptly stopped or its DAG run deleted before
failure handling completed, its acquisition record could remain marked
as running.

Subsequent acquisitions of that version would fail because the
persistent active-acquisition constraint remained in effect.

The problem was reproduced with acquisition 26, which was interrupted
after processing 94 of 240 documents.

### 12.2 Advisory Lock Solution

The revised implementation uses PostgreSQL session-level advisory locks.

Each acquisition obtains a lock associated with:

- Advisory lock namespace: 741001.
- Documentation version ID.

Locks are version-specific.

Different documentation versions can be acquired independently without
contending for the same version lock, subject to Airflow orchestration
constraints.

The acquisition retains the lock throughout its lifecycle.

Acquisition writes use the same PostgreSQL session that owns the lock.
Individual document transactions are committed without releasing the
session-level advisory lock.

Autocommit is disabled to preserve atomic document persistence.

If the lock-owning database session is lost, acquisition writes cannot
continue through that session.

The existing unique active-acquisition index is retained as an
additional database-level integrity safeguard.

### 12.3 Automatic Recovery

After obtaining the advisory lock, the synchronizer checks for
unfinished acquisition records associated with the same version.

Under the shared locking protocol, a remaining running record can
be recovered because the new session has obtained exclusive ownership.

The abandoned acquisition is marked failed with a recorded recovery
reason:

    Automatic recovery: previous acquisition no longer holds
    the version advisory lock

Previously committed observations and revisions are preserved.

A new acquisition is then initialized using the current manifest.

The replacement acquisition starts a fresh snapshot rather than
resuming the abandoned manifest. Unchanged content revisions are
reused, avoiding unnecessary content duplication.

This approach favors complete, independently verifiable snapshots
over partially resumed acquisition state.

### 12.4 Recovery Validation

The original abandoned acquisition was recovered successfully:

| Metric | Result |
|---|---|
| Abandoned acquisition | 26 |
| Preserved processed documents | 94 |
| Replacement acquisition | 30 |
| Replacement processed documents | 240 |
| New revisions | 0 |
| Unchanged documents | 240 |
| Replacement status | Success |

A second test deliberately interrupted an acquisition that was already
using the advisory locking protocol.

| Metric | Result |
|---|---|
| Interrupted acquisition | 32 |
| Preserved processed documents | 76 |
| Advisory locks remaining after termination | 0 |
| Replacement acquisition | 33 |
| Replacement processed documents | 240 |
| New revisions | 0 |
| Unchanged documents | 240 |
| Replacement status | Success |

The second test reproduced the original operational failure and
demonstrated successful automatic recovery without manual database
modification.

### 12.5 Concurrent Acquisition Validation

A PostgreSQL session manually acquired the advisory lock for Airflow
3.4.0, version ID 5.

An acquisition targeting that explicit release was then triggered.

The acquisition correctly failed with:

    RuntimeError: Documentation acquisition is already active:
    version_id=5

During this testing, the stable documentation alias unexpectedly resolved
to Airflow 3.4.1.

The pipeline acquired the new version successfully because its lock
identity was independent of the existing 3.4.0 lock.

This provided additional validation of version-specific locking and
automatic release discovery.

### 12.6 Recovery Limitations

Advisory locks are cooperative. All acquisition writers must follow
the same locking protocol.

A process that remains alive while holding its database session can
continue to hold its advisory lock even if it is no longer making
useful progress.

The implementation does not automatically classify long-running
acquisitions as abandoned based on elapsed time.

Recovery occurs after the previous session releases its lock, not
necessarily immediately when an Airflow task is marked stopped.

These limitations avoid unsafe recovery based solely on task age or
potentially stale orchestration metadata.

## 13. Airflow Orchestration

The acquisition DAG is:

    repository_intelligence_documentation

The DAG supports a parameterized list of documentation versions.

Default acquisition:

```json
{
  "versions": ["stable"]
}
```

Explicit historical acquisition:

```json
{
  "versions": ["3.3.1", "3.2.1", "3.1.7"]
}
```

Current orchestration characteristics:

- Manual triggering.
- One active DAG run.
- Sequential acquisition of requested versions.
- No automatic task retries.
- Two-hour task execution timeout.
- Explicit release-version validation.
- Structured acquisition summaries.

The execution timeout applies to the entire acquisition task, including
all versions requested in that invocation.

Automatic periodic documentation acquisition has not yet been enabled.

The current design supports future scheduled stable-release discovery
and periodic content revision checks.

## 14. Corpus Storage Measurements

### 14.1 Uncompressed Content

The following measurements represent the latest successful snapshots
for all eight acquired versions.

| Version | HTML | Plain text | OpenAPI YAML |
|---|---:|---:|---:|
| 3.4.1 | 6,723 kB | 2,538 kB | 546 kB |
| 3.4.0 | 6,604 kB | 2,499 kB | 541 kB |
| 3.3.1 | 5,631 kB | 2,115 kB | 455 kB |
| 3.2.1 | 4,556 kB | 1,735 kB | 377 kB |
| 3.1.7 | 4,055 kB | 1,522 kB | 351 kB |
| 3.0.6 | 3,659 kB | 1,352 kB | 276 kB |
| 2.11.0 | 5,730 kB | 2,035 kB | 181 kB |
| 2.10.5 | 5,702 kB | 2,025 kB | 181 kB |
| **Approximate total** | **41.7 MiB** | **15.5 MiB** | **2.8 MiB** |

The combined uncompressed content size is approximately 60 MiB.

These values are derived from rounded PostgreSQL size measurements.

### 14.2 Physical PostgreSQL Storage

| Table | Table size | Index size | Total size |
|---|---:|---:|---:|
| documentation_revisions | 21 MB | 464 kB | 21 MB |
| documentation_acquisition_items | 368 kB | 808 kB | 1,176 kB |
| documentation_documents | 528 kB | 456 kB | 984 kB |
| documentation_openapi_revisions | 504 kB | 80 kB | 584 kB |
| documentation_acquisition_runs | 48 kB | 64 kB | 112 kB |
| documentation_openapi_resources | 16 kB | 48 kB | 64 kB |
| documentation_openapi_observations | 16 kB | 32 kB | 48 kB |
| documentation_versions | 16 kB | 32 kB | 48 kB |

The total physical storage footprint is approximately 24 MiB.

PostgreSQL compression contributes to the relatively small physical
footprint.

Physical storage includes historical acquisition records, indexes,
TOAST storage, and other database overhead.

The uncompressed measurements describe current successful snapshots,
whereas physical storage describes the underlying tables. These
measurements are therefore not directly equivalent and should not be
used to calculate an exact compression ratio.

### 14.3 Implications for Retrieval

The existing corpus is sufficiently small to support experimentation
with additional retrieval structures using local infrastructure.

Potential additions include:

- Section-aware document chunks.
- PostgreSQL full-text search indexes.
- Structured API operation records.
- Retrieval evaluation datasets.
- Vector embeddings, if justified by evaluation.

The measurements establish a baseline against which the storage
requirements of these additions can be evaluated.

## 15. Validation Results

### 15.1 Document Integrity

| Metric | Result |
|---|---:|
| Manifest items | 1,813 |
| Processed items | 1,813 |
| Unique document IDs | 1,813 |
| Unique revision IDs | 1,813 |
| Missing revisions | 0 |
| Empty revisions | 0 |

All documents in the latest successful snapshots reference stored,
nonempty content.

Unique revision IDs do not imply that every document contains unique
text across releases.

### 15.2 OpenAPI Integrity

| Metric | Result |
|---|---:|
| Observations | 14 |
| Unique resource IDs | 14 |
| Unique revision IDs | 14 |
| Missing revisions | 0 |
| Invalid revisions | 0 |

All acquired OpenAPI observations reference stored specification
revisions that satisfy the implemented integrity checks.

### 15.3 Functional Validation

| Validation | Result |
|---|---|
| Stable-version resolution | Passed |
| New-release discovery | Passed |
| Historical manifest retrieval | Passed |
| Historical HTML extraction | Passed |
| Swagger specification discovery | Passed |
| Redoc specification discovery | Passed |
| UTF-8 content decoding | Passed |
| Empty manifest rejection | Passed |
| Duplicate manifest path rejection | Passed |
| Unexpected document rejection | Passed |
| Incorrect version rejection | Passed |
| Initial revision creation | Passed |
| Unchanged revision reuse | Passed |
| Changed revision creation | Passed |
| Reverted content preservation | Passed |
| Duplicate processing prevention | Passed |
| OpenAPI revision tracking | Passed |
| Atomic rollback on OpenAPI failure | Passed |
| Incomplete acquisition completion rejection | Passed |
| Concurrent acquisition prevention | Passed |
| Version-specific advisory locking | Passed |
| Automatic lock release after interruption | Passed |
| Automatic abandoned-acquisition recovery | Passed |
| Complete replacement acquisition | Passed |
| Final document integrity | Passed |
| Final OpenAPI integrity | Passed |

Validation was performed through a combination of temporary test DAGs,
production acquisition runs, application logs, and independent SQL queries.

Temporary synthetic test records and test DAGs were removed after
validation.

The complete validation procedure is not yet implemented as a retained
automated regression test suite. Such a suite would improve future
maintainability and confidence during refactoring.

Unexpected redirect rejection is implemented but was not independently
exercised using a controlled redirect test.

## 16. Reproducible Analytical Queries

The following queries reproduce the principal corpus measurements.

### 16.1 Latest Successful Corpus Inventory

```sql
WITH latest AS (
    SELECT DISTINCT ON (version_id)
        id,
        version_id,
        expected_documents,
        processed_documents
    FROM documentation_acquisition_runs
    WHERE status = 'success'
      AND includes_openapi
    ORDER BY version_id, completed_at DESC, id DESC
)
SELECT
    v.package,
    v.version,
    l.id AS run_id,
    l.expected_documents,
    l.processed_documents,
    (
        SELECT COUNT(*)
        FROM documentation_openapi_observations o
        WHERE o.acquisition_run_id = l.id
    ) AS openapi_specs
FROM latest l
JOIN documentation_versions v
    ON v.id = l.version_id
ORDER BY string_to_array(v.version, '.')::int[] DESC;
```

### 16.2 Document Snapshot Integrity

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
    COUNT(*) AS manifest_items,
    COUNT(i.processed_at) AS processed_items,
    COUNT(DISTINCT i.document_id) AS unique_documents,
    COUNT(DISTINCT i.revision_id) AS unique_revisions,
    COUNT(*) FILTER (
        WHERE r.id IS NULL
    ) AS missing_revisions,
    COUNT(*) FILTER (
        WHERE TRIM(r.content_text) = ''
           OR TRIM(r.content_html) = ''
    ) AS empty_revisions
FROM latest l
JOIN documentation_acquisition_items i
    ON i.acquisition_run_id = l.id
LEFT JOIN documentation_revisions r
    ON r.id = i.revision_id;
```

### 16.3 OpenAPI Snapshot Integrity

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
    COUNT(*) AS observations,
    COUNT(DISTINCT o.resource_id) AS unique_resources,
    COUNT(DISTINCT o.revision_id) AS unique_revisions,
    COUNT(*) FILTER (
        WHERE r.id IS NULL
    ) AS missing_revisions,
    COUNT(*) FILTER (
        WHERE TRIM(r.content_yaml) = ''
           OR r.path_count <= 0
           OR r.openapi_version NOT LIKE '3.%'
    ) AS invalid_revisions
FROM latest l
JOIN documentation_openapi_observations o
    ON o.acquisition_run_id = l.id
LEFT JOIN documentation_openapi_revisions r
    ON r.id = o.revision_id;
```

### 16.4 Uncompressed Corpus Size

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
    v.version,
    (
        SELECT pg_size_pretty(
            SUM(OCTET_LENGTH(r.content_html))
        )
        FROM documentation_acquisition_items i
        JOIN documentation_revisions r
            ON r.id = i.revision_id
        WHERE i.acquisition_run_id = l.id
    ) AS html_size,
    (
        SELECT pg_size_pretty(
            SUM(OCTET_LENGTH(r.content_text))
        )
        FROM documentation_acquisition_items i
        JOIN documentation_revisions r
            ON r.id = i.revision_id
        WHERE i.acquisition_run_id = l.id
    ) AS text_size,
    (
        SELECT pg_size_pretty(
            SUM(OCTET_LENGTH(r.content_yaml))
        )
        FROM documentation_openapi_observations o
        JOIN documentation_openapi_revisions r
            ON r.id = o.revision_id
        WHERE o.acquisition_run_id = l.id
    ) AS openapi_size
FROM latest l
JOIN documentation_versions v
    ON v.id = l.version_id
ORDER BY string_to_array(v.version, '.')::int[] DESC;
```

### 16.5 Physical Database Storage

```sql
SELECT
    relname AS table_name,
    pg_size_pretty(
        pg_table_size(relid)
    ) AS table_size,
    pg_size_pretty(
        pg_indexes_size(relid)
    ) AS index_size,
    pg_size_pretty(
        pg_total_relation_size(relid)
    ) AS total_size
FROM pg_catalog.pg_statio_user_tables
WHERE relname LIKE 'documentation_%'
ORDER BY pg_total_relation_size(relid) DESC;
```

### 16.6 Historical OpenAPI Metadata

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
    v.version,
    o.document_path,
    o.renderer,
    r.openapi_version,
    r.api_version,
    r.path_count,
    LENGTH(r.content_yaml) AS yaml_characters,
    r.content_hash
FROM latest l
JOIN documentation_versions v
    ON v.id = l.version_id
JOIN documentation_openapi_observations o
    ON o.acquisition_run_id = l.id
JOIN documentation_openapi_revisions r
    ON r.id = o.revision_id
ORDER BY
    string_to_array(v.version, '.')::int[] DESC,
    o.document_path;
```

### 16.7 Acquisition History

```sql
SELECT
    v.package,
    v.version,
    r.id AS run_id,
    r.status,
    r.includes_openapi,
    r.expected_documents,
    r.processed_documents,
    r.new_documents,
    r.new_revisions,
    r.unchanged_documents,
    r.started_at,
    r.completed_at,
    r.completed_at - r.started_at AS duration,
    r.error_message
FROM documentation_acquisition_runs r
JOIN documentation_versions v
    ON v.id = r.version_id
ORDER BY r.id;
```

### 16.8 Interruption Recovery Evidence

```sql
SELECT
    v.version,
    r.id AS run_id,
    r.status,
    r.expected_documents,
    r.processed_documents,
    r.new_documents,
    r.new_revisions,
    r.unchanged_documents,
    r.completed_at,
    r.error_message
FROM documentation_acquisition_runs r
JOIN documentation_versions v
    ON v.id = r.version_id
WHERE r.id IN (26, 30, 31, 32, 33)
ORDER BY r.id;
```

These acquisition IDs correspond to the original local validation
environment and may differ in another deployment.

### 16.9 Active Documentation Advisory Locks

```sql
SELECT
    v.package,
    v.version,
    v.id AS version_id,
    l.pid,
    l.granted
FROM pg_locks l
JOIN documentation_versions v
    ON v.id = l.objid::bigint
WHERE l.locktype = 'advisory'
  AND l.classid = 741001
  AND l.objsubid = 2
  AND l.database = (
      SELECT oid
      FROM pg_database
      WHERE datname = current_database()
  )
ORDER BY v.version;
```

## 17. Known Limitations

### 17.1 Manifest Coverage

Complete manifest coverage means every document listed in the published
search index was acquired.

It does not establish that every documentation resource published by
Apache Airflow is represented in the corpus.

Unindexed pages, external resources, downloadable files, and other
supplemental materials may require separate discovery.

### 17.2 Historical Coverage

The corpus contains representative historical releases rather than
every Apache Airflow release.

Exact-version acquisition may be necessary when validating specific
historical problems.

### 17.3 Documentation Package Coverage

Provider documentation is independently versioned and is not included
in the initial corpus.

Some recurring problems may therefore require additional documentation
packages before meaningful gap analysis is possible.

### 17.4 Plain Text Extraction

Plain text extraction is intentionally preliminary.

Flattened text can lose:

- Heading hierarchy.
- Code indentation.
- Table relationships.
- Admonition boundaries.
- Link destinations.
- Section anchors.

The preserved HTML provides the source for more sophisticated
retrieval-oriented extraction.

### 17.5 Dynamic Content

OpenAPI specifications are acquired through recognized Swagger UI
and Redoc initialization patterns.

Other JavaScript-rendered documentation formats may require additional
extraction strategies.

### 17.6 Content Hashing

HTML content hashes detect changes in the extracted representation.

A hash change does not necessarily indicate a meaningful documentation
change. Formatting, generated markup, or structural changes may produce
new hashes without changing the underlying meaning.

Semantic change detection is outside the current implementation.

### 17.7 Snapshot Consistency

An acquisition retrieves documents sequentially over a period of time.

The resulting snapshot records the content observed during that
acquisition, but does not guarantee that every page was published
simultaneously or remained unchanged throughout acquisition.

### 17.8 Documentation Correctness

Successful acquisition and integrity validation establish that content
was retrieved and stored.

They do not establish that the documentation is accurate, sufficiently
complete, or appropriate for a specific user problem.

Those questions belong to subsequent gap detection and validation.

### 17.9 Automated Regression Coverage

Functional validation has been extensive, but much of it was performed
through temporary test DAGs and manual database inspection.

Retained automated tests should be introduced to protect acquisition,
revision, transaction, and recovery behavior against future changes.

## 18. Next Milestone: Searchable Documentation Retrieval

The next milestone will transform the acquired corpus into a
retrieval-oriented analytical resource.

### 18.1 Retrieval Requirements

The retrieval system should support:

- Explicit documentation version filtering.
- Documentation package filtering.
- Section-level retrieval.
- Source URL and anchor preservation.
- Document title and heading context.
- Technical terminology.
- Exact error messages.
- Configuration identifiers.
- Python class and function names.
- API paths and HTTP operations.
- Reproducible relevance evaluation.

### 18.2 Structure-Aware Chunking

Documentation should be divided into meaningful retrieval units using
the preserved HTML structure.

Potential chunk boundaries include:

- Headings and subsections.
- Concept explanations.
- Configuration entries.
- Troubleshooting procedures.
- Code examples.
- Tables.
- Generated API reference entries.

Chunking should preserve sufficient surrounding context to make
retrieved content understandable and actionable.

Very large documents, including release notes and configuration
references, require particular attention.

Arbitrary fixed-length splitting should not be adopted without
evaluating its impact on retrieval quality.

### 18.3 OpenAPI Retrieval

OpenAPI specifications require a structured retrieval strategy rather
than relying exclusively on raw YAML text.

Potential retrieval units include:

- API paths.
- Individual HTTP operations.
- Parameters.
- Request bodies.
- Responses.
- Authentication requirements.
- Referenced schemas.

Each retrieval unit should retain its relationship to the original
specification revision and documentation release.

### 18.4 Baseline Retrieval Strategy

PostgreSQL full-text search should be implemented and evaluated as
the initial retrieval baseline.

This provides:

- Deterministic retrieval.
- Low infrastructure overhead.
- Version-aware SQL filtering.
- Inspectable ranking behavior.
- Reproducible evaluation.
- No external model dependency.

Technical identifiers and exact error messages may require supplemental
matching strategies because conventional linguistic tokenization and
stemming do not necessarily preserve all technical search semantics.

Vector embeddings and hybrid retrieval should be considered only
after establishing the strengths and weaknesses of the baseline.

### 18.5 Evaluation

Retrieval quality should be evaluated using known recurring problem
families identified during repository analysis:

1. Missing log hostname.
2. Transaction reconnection and PendingRollbackError.
3. Serialization and downgrade problems.
4. Execution timeout behavior.
5. DAG version inflation.

These problem families provide practical starting points for evaluating
whether the retrieval system can locate relevant documentation.

Evaluation should distinguish between:

- Retrieval failure.
- Missing source coverage.
- Version mismatch.
- Documentation inadequacy.
- Software defects that do not indicate documentation gaps.

A retrieval system failing to find relevant documentation is not,
by itself, sufficient evidence that the documentation does not exist.

## 19. Conclusion

The versioned documentation acquisition and storage milestone is
complete.

The Repository Intelligence Pipeline now maintains a validated
documentation corpus containing 1,813 versioned pages and 14 OpenAPI
specifications across eight Apache Airflow releases.

The implementation preserves content revisions, supports complete
acquisition snapshots, prevents concurrent same-version acquisitions,
and automatically recovers abandoned acquisition records.

The corpus operates using the existing local Airflow and PostgreSQL
infrastructure without introducing additional hosted services or
external model dependencies.

The next phase will establish searchable, version-aware retrieval
capabilities and evaluate their suitability for evidence-based
documentation gap detection.