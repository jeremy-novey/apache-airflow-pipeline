# Documentation retrieval investigation and approved design

Step 5.5.5.1 verified the effective corpus and inspected stored source
structures. Step 5.5.5.2 defined the retrieval units and requirements and
received owner approval. Step 5.5.5.3 will design structure-aware document
chunking. Retrieval implementation and schema deployment are pending.

## Corpus verification

On December 11, 2026, read-only queries against the local
`repository_intelligence` database selected eight core Airflow releases,
1,813 manifest pages, and 14 OpenAPI specification revisions. Every selected
manifest item resolved to an HTML revision. The checks found zero missing
revisions and zero HTML or preliminary text values empty under `btrim`.
An HTML shell can pass that check while offering little searchable text.

| Airflow release | Acquisition | HTML pages | OpenAPI specs |
|---|---:|---:|---:|
| 2.10.5 | 23 | 246 | 1 |
| 2.11.0 | 22 | 246 | 1 |
| 3.0.6 | 21 | 197 | 2 |
| 3.1.7 | 20 | 204 | 2 |
| 3.2.1 | 19 | 209 | 2 |
| 3.3.1 | 18 | 231 | 2 |
| 3.4.0 | 33 | 240 | 2 |
| 3.4.1 | 31 | 240 | 2 |

For 3.4.0, selection excluded failed run 32, earlier eligible run 30, and
non-OpenAPI success 10. Counts establish coverage of the selected manifests.
Provider packages, unacquired releases, and unindexed pages remain outside
that coverage. See the [corpus acquisition report](documentation-corpus.md)
for acquisition and integrity methodology.

### Reproduce the inventory

Run against the authorized Repository Intelligence database. Use the
acquisition observations to resolve revisions. A revision's original
acquisition and the acquisition that observes it can differ.

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;

WITH latest AS (
    SELECT DISTINCT ON (version_id) id, version_id, completed_at
    FROM documentation_acquisition_runs
    WHERE status = 'success' AND includes_openapi
    ORDER BY version_id, completed_at DESC, id DESC
),
pages AS (
    SELECT i.acquisition_run_id,
           count(*) AS manifest_items,
           count(r.id) AS resolved_html,
           count(*) FILTER (WHERE r.id IS NULL) AS missing_revisions,
           count(*) FILTER (WHERE length(btrim(r.content_html)) = 0) AS empty_html,
           count(*) FILTER (WHERE length(btrim(r.content_text)) = 0) AS empty_text
    FROM latest l
    JOIN documentation_acquisition_items i ON i.acquisition_run_id = l.id
    LEFT JOIN documentation_revisions r ON r.id = i.revision_id
    GROUP BY i.acquisition_run_id
),
specs AS (
    SELECT o.acquisition_run_id, count(*) AS observations,
           count(DISTINCT r.id) AS spec_revisions
    FROM latest l
    JOIN documentation_openapi_observations o ON o.acquisition_run_id = l.id
    LEFT JOIN documentation_openapi_revisions r ON r.id = o.revision_id
    GROUP BY o.acquisition_run_id
)
SELECT v.package, v.version, l.id AS acquisition_id, l.completed_at,
       p.manifest_items, p.resolved_html, p.missing_revisions,
       p.empty_html, p.empty_text, s.observations, s.spec_revisions
FROM documentation_versions v
LEFT JOIN latest l ON l.version_id = v.id
LEFT JOIN pages p ON p.acquisition_run_id = l.id
LEFT JOIN specs s ON s.acquisition_run_id = l.id
ORDER BY v.package, v.version;

ROLLBACK;
```

For targeted inspection, use the same `latest` CTE in a read-only transaction.
For HTML, join `documentation_acquisition_items` on `acquisition_run_id`
and `documentation_revisions` on the item's `revision_id`. Select
`document_path`, revision ID, and `content_html`. For YAML, join
`documentation_openapi_observations` on `acquisition_run_id`, then join
`documentation_openapi_revisions` on the observation's `revision_id`.
Select the originating `document_path`, revision ID, and `content_yaml`.
Join `documentation_openapi_resources` through the revision's `resource_id`
for the specification URL.

The investigation parsed HTML with the installed Beautiful Soup
`html.parser` and YAML with PyYAML `safe_load` in the existing Airflow
runtime. It summarized targeted samples in memory. To repeat the HTML
comparison, filter to 2.10.5, 3.0.6, and 3.4.1 and sample `index`,
`core-concepts/tasks`, `configurations-ref`, `release_notes`,
`troubleshooting`, `administration-and-deployment/logging-monitoring/logging-tasks`,
`_api/airflow/hooks/index`, `_api/airflow/hooks/base/index`,
`stable-rest-api-ref`, and the simple auth manager reference where present.
Inspect heading and ancestor IDs, `span[id]` aliases, `dl.py` signatures
and descriptions, `pre` text, table headers and rows, and admonition classes.
For all 14 specifications, enumerate recognized HTTP method keys under
`paths`, record operation IDs and path-level parameters, and walk `$ref`
values. Check each local JSON Pointer against its own specification,
decoding `~1` and `~0` in pointer components.

## Representative stored structures

| Source | Observation |
|---|---|
| Tasks and landing pages | Sampled Tasks anchors were on enclosing sections, without heading permalink elements. Landing pages had multiple top-level headings. |
| Configuration reference | `[logging] remote_logging` has section ID `remote-logging` and alias `config-logging-remote-logging`. Its definition list gives type, default, and `AIRFLOW__LOGGING__REMOTE_LOGGING`. Option-depth heading counts were 360, 294, and 346 across the three sampled releases. |
| Generated hooks API | The hooks index lists submodules. The base module uses anchored `dt` definitions inside `dl.py`, including `airflow.hooks.base.BaseHook.get_connection`. The sampled `get_hook` signature gained `hook_params` between 2.10.5 and 3.0.6. The 3.4.1 page documents `DiscoverableHook` and members. |
| Code, tables, and admonitions | Highlighted `pre` elements split tokens among spans while retaining indentation. The 3.4.1 Tasks retry table has distinct header and body rows. Logging and API pages include typed notes and see-also blocks. |
| Troubleshooting | “LocalTaskJob killed” appears in 2.10.5 and “TaskRunner killed” in 3.0.6. The 3.4.1 task-state problem has meaning, investigation, and causes subsections and a literal executor-state message with placeholders. |
| Release notes | The 3.4.1 page includes a 101-item 3.4.1 bug-fix list and 3.4.0 “Task Loops” notes. Repeated categories in 2.10.5 vary in depth and can have generated IDs such as `id1`. |
| Dynamic references | The 2.10.5 REST page is a 66-character Redoc shell with no visible text. The 3.4.1 page includes a heading and reference container. The associated YAML provides operations in both cases. |

The public specification has 62 paths and 89 operations in 2.10.5,
72 paths and 99 operations in 3.0.6, and 94 paths and 134 operations in
3.4.1. The older `GET /dags/{dag_id}/dagRuns` inherits a path-level
`DAGID` reference. The 3.4.1 `/api/v2/dags/{dag_id}/dagRuns` path has
separate GET, POST, and PATCH operations. All 14 specifications had
operation IDs unique within each specification and resolvable local
pointers in the inspection. This was a structural check. Full OpenAPI
conformance and renderer-specific permalinks remain unverified.
Keep specification format, declared API version, and documentation
release distinct. The 2.11.0 public YAML declares API version 2.10.5.

## Approved retrieval representation

Specialized extractors feed a common representation with four logical
unit types. A logical unit identifies citable evidence. One or more
physical chunks carry its searchable passages. Rank one result per
logical unit and surface the best matching passage.

The result must identify package, exact release, selected acquisition,
source document or specification and revision, original URL, and actual
source locator. Preserve logical unit key, parent and source order,
heading or symbol context, local body and ordered blocks, algorithm
version, and the chunk ordinal and covered block range. Keep display
content with original formatting and separate search projections for
title, local prose, inherited context, exact identifiers, and literals.
Search results may assemble provenance from related records.

| Unit | Boundary and metadata |
|---|---|
| Narrative section | Prefer stored section nesting, falling back to heading order within the container. Retain local prose, heading trail, and meaningful intro blocks. A container with only children supplies context. |
| Configuration entry | Use the option under its group. Preserve group, key, environment variable, aliases, labeled fields, version notes, and examples. |
| Python API symbol | Pair the definition signature and description. Retain fully qualified name, symbol kind, enclosing class or module, documented parameters and returns, and distinct signature forms. Extract anchored nested members independently. |
| OpenAPI operation | Use HTTP method and literal path within one specification. Retain operation ID, tags, effective parameters and security, requests, responses, and references. Preserve the association with the originating reference page. |

For logical identity, prefer the actual narrative anchor, group plus key,
qualified symbol plus kind, or method plus path, scoped to the source.
Use a deterministic structural locator when a semantic locator is absent.
Structural fallback may shift with source edits. Cross-release equivalence
requires separate evidence. Scope generated unit identity to source
revision and extraction algorithm version, then add a deterministic
chunk ordinal to identify each physical passage.

Inherit short contextual labels from parents and keep substantive text
with its owner. Use observed IDs and preserve aliases verbatim. If an
anchor is absent or ambiguous, cite an unambiguous ancestor or the page
and show the structural trail. Internal structural locators should never
appear as invented URL fragments.

## Boundaries and experimental defaults

Start with structure and subdivide in source order when size warrants.
Use a soft target of 3,000 characters of local search text and subdivide
above 6,000 where suitable boundaries exist. Count before inherited
context. Prefer paragraphs and complete list items, and retain headers
when dividing tables by row. Preserve intact display blocks for code
and complex tables. If a large block needs searchable passages, retain
source offsets and an exact projection for literals that cross a boundary.
Record indivisible oversized exceptions. Retain short substantive units
and inherit minimal context. Account for navigation and empty wrappers
as intentional exclusions where appropriate.

Release notes are a narrative subtype. Derive the subject release and
optional date from explicit enclosing release headings and inherit them
through categories and entries. Preserve headings and issue references,
and leave ambiguous subject releases unset with a diagnostic. For “Task
Loops” observed in the 3.4.1 documentation under the 3.4.0 heading, the
documentation release is 3.4.1 and the subject release is 3.4.0. These
fields have independent filter semantics.

For OpenAPI, combine path-level and operation-level parameters using
parameter name and location for overrides. Preserve effective security,
including explicit overrides that remove inherited security. Retain
literal server and path information separately. Resolve local wrapper
pointers where needed to interpret parameters or responses. Bound schema
summaries in the search projection to one schema-reference hop and
2,000 characters per operation. Keep names and pointers beyond that
budget. Detect cycles and record unresolved or unsupported references.
Perform no external fetches. Cite the actual reference page and YAML
with a structured operation locator until renderer fragments are verified.

## Generation, coverage, and publication

Generate reproducibly from a source revision and an extraction algorithm
version. Version parser behavior and configuration when it changes output.
Identical inputs must produce identical keys, order, and searchable
content. Retries must be idempotent. Keep distinct provenance when content
returns from state A to B to A. Content-based deduplication across distinct
revisions can wait for evidence of a material storage cost.

Derive snapshot membership from manifest and specification observations.
Reuse unchanged revision output across acquisitions and retain multiple
originating pages for a shared specification without generating its
operations repeatedly.

Build and validate a candidate extraction generation independently of the
published generation. Publish a complete validated generation atomically.
An existing valid generation for the selected snapshot stays visible
while its replacement is built or if validation fails. If the latest
eligible acquisition has no complete published generation, expose pending
status for that release. Never mix active and candidate content in one
result set, expose partial results, or substitute a superseded acquisition.

Account for source blocks and operation candidates with outcomes for
successful extraction, intentional exclusion, unsupported structure,
and extraction failure. Record counts and representative source locators
with reasons, including whether affected content is substantive. Keep
coverage review part of publication validation. Substantive content must
never disappear silently. The physical diagnostics model and escalation
rules for recognized unsupported structures remain open.

## Search and evaluation

Use deterministic PostgreSQL full-text search for natural language.
Filter by exact package, release, and effective snapshot before ranking.
Preserve original identifiers. Exact matching is case-sensitive for
environment variables, Python symbols, configuration keys, API paths,
and operation IDs. Retain configuration group context. HTTP methods may
match case-insensitively. Literal error matching can normalize whitespace
under explicit rules while preserving punctuation and placeholders.
Treat queries with instantiated placeholder values as a separate evaluation
case. Rank precise technical and local matches ahead of incidental
inherited matches, with deterministic tie-breaking. Embeddings and
external AI dependencies are outside this stage.

Use separate development and held-out queries. Tune on development queries
and reserve held-out judgments for acceptance. Use the five recurring
problem families from the [recurring problems report](recurring-problems.md)
to seed representative queries. Use issue 74716 in the execution-timeout
evidence set. Record the query, package, release, selected acquisition,
expected evidence, returned ranks, and failure category. Distinguish
extraction failures, ranking errors, missing source coverage, and
insufficient relevance judgments.

| Control | Expected result |
|---|---|
| `AIRFLOW__LOGGING__REMOTE_LOGGING` in 2.10.5 and 3.4.1 | Requested release's configuration entry with group and verified anchors. A wrong-case exact query does not match the identifier field. |
| `airflow.hooks.base.BaseHook.get_hook` in 2.10.5 and 3.0.6 | Anchored symbol with its release-specific signature. |
| Stored 3.4.1 executor-state template | Literal message and its troubleshooting context, including placeholders. |
| `PATCH /api/v2/dags/{dag_id}/dagRuns` in 3.4.1 | `bulk_dag_runs`, with effective operation context and specification revision. |
| 2.10.5 DAG-run API search | Older literal path and inherited `DAGID` parameter. |
| “Task Loops” in 3.4.1 documentation | Narrative result with 3.4.0 subject release and the observed heading trail. |
| Missing anchor or unavailable package or release | Verifiable fallback citation for the anchor case, and explicit coverage status without release substitution for unavailable sources. |
| Snapshot change or candidate rebuild | Reused unchanged output, no failed-run leakage, and no visible candidate content before atomic publication. |

Approved initial acceptance targets:

- **Provenance and isolation:** 100% of evaluated results trace to eligible
  observed revisions. Zero wrong-release, failed-run, or unverified-fragment
  citations.
- **Determinism and reuse:** identical results on repeat generation,
  with no duplicate output from retries or shared observations. A failed
  build or validation leaves the active generation intact.
- **Extraction:** one operation unit per recognized method/path pair in
  each selected specification. Representative fixtures preserve tested
  hierarchy, aliases, code formatting, table relationships, configuration
  labels, Python signatures, and subject releases. Coverage accounting
  reports all four outcomes.
- **Exact retrieval:** 100% of agreed positive identifier, method/path,
  and literal error controls place the intended unit in the top three.
- **Prose retrieval:** at least 20 judged prose queries spanning all five
  recurring problem families for acceptance, with a judged relevant unit
  in the top five for at least 80% and mean reciprocal rank at five of
  at least 0.60. Report raw counts. Incomplete relevance judgments do
  not support corpus-wide recall estimates.

## Limitations and open implementation questions

HTML inspection sampled three releases and selected page types. Anchor
coverage, unfamiliar markup, and failure diagnostics need verification
during implementation. The installed parser versions describe the
inspection environment. Choose how production generation records its
parser and configuration versions. Define physical keys and storage,
generation retention and publication transactions, the handling of
concurrent acquisition and generation, index and ranking configuration,
and held-out set stewardship before their respective implementation steps.
Evaluate template-aware matching and standalone schema retrieval only
if baseline errors justify them. Step 5.5.5.3 is the next design boundary.
