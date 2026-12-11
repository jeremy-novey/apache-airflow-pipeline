# Documentation retrieval investigation and approved design

Step 5.5.5.1 verified the effective corpus and inspected stored source
structures. Step 5.5.5.2 defined the retrieval units and requirements and
received owner approval. The owner also approved the structure-aware HTML
extraction design in step 5.5.5.3 and the OpenAPI extraction design in
step 5.5.5.4 and the provenance contract in step 5.5.5.5. Step 5.5.5.6
begins with relational storage design.
Retrieval implementation and schema deployment are pending.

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
if baseline errors justify them.

## Approved HTML extraction design — 5.5.5.3

### Evidence and extractor contract

Targeted inspection of stored 2.10.5, 3.0.6, and 3.4.1 HTML used the
read-only method above. Configuration options used direct field lists,
including singular and plural environment-variable labels. Provider
overview sections contained distinct prose. Python API definitions
paired direct `dt` and `dd` children and nested anchored members under
class descriptions. Linked autosummary rows contained descriptions.
Older release notes nested bug fixes within Significant Changes, while
the 3.4.1 release had a direct 101-item bug-fix list. Some entries had
nested lists, and the sampled direct items lacked IDs. Highlighted
code divided text among spans, while the current Tasks retry table
provided separate headers and body rows. Older REST pages held empty
Redoc shells. The 3.4.1 reference had a heading, empty viewer, and pager.

Accept one stored revision and emit units, ordered blocks, chunks, anchors,
and diagnostics. Use the installed Beautiful Soup with explicit
`html.parser` and version the parser and extraction settings with the
algorithm. Keep the extractor independent of persistence, Airflow,
network access, and search ranking. Prefer the preserved main-content
root and accept historical body or fragment roots. Index IDs and
legacy named anchors before filtering.

### Traversal and ownership

Walk direct children in source order. Use paths as classification hints
and DOM evidence for actual boundaries. Track section, release, category,
configuration group, and symbol context. Specialized regions claim only
their own bodies and delegate nested boundaries. The common renderer
emits typed blocks with ordered children and inline runs. A list item,
admonition, or table owns its compound contents. Its child paragraphs do
not also enter the top-level block stream. Inherited labels remain
separate search context.

| Region | Boundary and ownership |
|---|---|
| Narrative | Prefer explicit section ancestry, falling back to a heading stack local to the containing region. Support multiple top-level headings and skipped levels. Keep substantive preambles and short sections. Heading-only parents provide context. |
| Configuration | Recognize bracketed groups and option-shaped sections. Own descriptions, version notes, examples, labels, and values. Pair direct terms with following definitions, map known labels while preserving original and unknown labels, and retain explicit variable values with original case. Keep provider and group introductions as narrative. |
| Python API | Pair direct signature runs and descriptions in Python-domain definitions. Preserve distinct signatures, source-link metadata, and nested symbol ownership. A shared description has one body owner and explicit references to each applicable symbol. Results must label shared descriptive content separately from symbol-specific evidence. Exclude an autosummary description only when a local definition demonstrably duplicates it. |
| Release note | Derive subject release and optional date from explicit release headings. Clear uncertain subject state at an ambiguous boundary and report it. Use DOM category ancestry. A titled change or direct category list item is a unit. Supporting paragraphs and nested lists stay with it. Preserve literal issue markers and observed links. |
| Dynamic reference | Recognize viewer candidates from markup. Confirm shell disposition using the selected snapshot's specification observation. Preserve other substantive HTML, and diagnose unconfirmed viewers. A confirmed empty shell produces no search chunk. |

Preserve code character order, whitespace, and trailing newlines across
highlight spans, with explicit line breaks represented as newlines.
Preserve table captions, header roles, cell order and spans, nested
lists and numbering, definition-list associations, admonition type and
title, links and raw targets, and exact inline technical text. Transparent
wrappers delegate to children. Record lost semantics for unsupported
structures even if a fallback recovers text.

### Keys, citations, and passage lengths

Use semantic keys scoped to package, exact release, source, and unit type.
Prefer owning narrative anchors, configuration group and key, and
qualified Python name and kind. Structural fallback uses a root-relative
tag path with zero-based same-tag sibling ordinals computed before
filtering. Use text-run ordinals or rendered character intervals for
slices. Disambiguate independent key collisions with a structural
locator and a diagnostic. Generated identity adds revision and algorithm
version. Physical identity adds a deterministic chunk ordinal.

Use a unique observed owning anchor for citation and preserve associated
aliases exactly. A child or example anchor belongs to its own region.
For ambiguous or absent IDs, use a verified ancestor or page URL and
carry the heading trail. Never expose an internal locator as a URL fragment.

Use the experimental 3,000-character soft target and 6,000-character
subdivision threshold. Ordinary units at or below the threshold remain
whole. Subdivide larger units in source order at paragraphs, complete
items, and safe table-row boundaries. Prefer the earlier boundary on
ties, keep a lead-in with its block, and merge short tails when the
ceiling permits. Preserve complex tables and code as intact display
blocks. Use contiguous line-aligned code passages or paragraph and
sentence boundaries for oversized search projections. Retain offsets and
unit-level exact literals for queries spanning slices. Record an oversized
exception when no safe split exists.

Record both local passage length and final indexed text length as Unicode
character counts. For deterministic accounting, join nonempty local
block projections with one newline, with no extra leading or trailing
separator. Count embedded newlines and preserved whitespace in a code
projection as emitted. Local length excludes repeated table headers and
inherited labels. For final indexed text, prepend the ordered inherited
labels and any repeated table headers as separate nonempty components,
using one newline between components and the local projection. Count all
inserted separators and repeated context. When search fields are kept
separate, record those component lengths and the same canonical joined
length. Dedicated exact literal projections remain separate from this
passage budget and are accounted for independently.

### Coverage and initial audit

Reconcile disjoint candidates inventoried before filtering. Record
successful extraction, intentional exclusion, unsupported structure, or
failure, with locator, reason, and substantive status. Derive compound
summaries from delegated leaf outcomes. Narrow intentional exclusions
include verified pagers, internal tables of contents, proven duplicate
summaries, and confirmed empty viewer shells. Inspect unique prose inside
navigation-shaped regions. Duplicate ownership, unexplained candidates,
and broken locators fail validation.

Require explicit owner approval for coverage exceptions. Retain a
reproducible record with source revision, structural locator, reason,
recovered content, reviewer, and applicable extraction algorithm version.
Do not carry an exception forward automatically when relevant inputs
change. Unreviewed unsupported substantive content blocks publication.

Before initial publication, audit the entire effective HTML corpus and
report unit and chunk distributions, unsupported structures, failures,
anchor diagnostics, oversized exceptions, exclusions, zero-chunk
documents, duplicate ownership, and unexplained coverage candidates.
This audit is a publication requirement and remains pending implementation.

### Fixtures and limitations

| Fixture | Expected output |
|---|---|
| Historical and current `remote_logging` | One short entry and chunk per reduced fixture, group context, exact variable, both anchors, and original labels. Include a plural-variable fixture. |
| 2.10.5 and 3.0.6 `BaseHook.get_hook` | Separate class and method ownership, with the later `hook_params` signature. Add a synthetic shared-description case with explicit attribution. |
| 3.4.1 troubleshooting and Tasks | Child sections inherit problem context. Preserve the executor template, highlighted code including newlines, typed notes, and header-to-cell associations. |
| Historical and current release-note lists | Direct entries own nested content and retain distinct keys with a verified category citation. Reconcile all 101 direct items in the 3.4.1 bug-fix category. The Task Loops section carries subject release 3.4.0 within documentation release 3.4.1. |
| Historical and current REST shells | Zero chunks for a confirmed shell. An absent observation produces a diagnostic. Any surrounding prose retains an owner. |
| Synthetic boundary and length controls | Cover duplicate IDs, skipped headings, unknown embeds, merged cells, overloads, long code, and literal matching across slices. Assert exact local and indexed length accounting, one body owner, and deterministic output. |

The targeted samples did not establish the corpus-wide incidence of
heading-less content, overloads, complex tables, or embeds. Use whole-page
audits in addition to reduced fixtures. Chunk thresholds and the cost of
shared description and literal projections remain empirical questions.

## Approved OpenAPI extraction design — 5.5.5.4

### Effective inventory and observations

Using the snapshot selection and specification joins above, inspect each
of the 14 stored YAML revisions with a duplicate-key-rejecting safe
loader. Count recognized method keys under `paths` regardless of whether
their content can be extracted. Inspect context and reference occurrences
before expanding targets.

| Format | Specs | Paths | Operation candidates |
|---|---:|---:|---:|
| 3.0.3 | 2 | 124 | 178 |
| 3.1.0 | 12 | 523 | 737 |
| Total | 14 | 647 | 915 |

The 3.0.3 specifications declare root server `/api/v1` and root
`security: []`, with 72 path items declaring parameters across both
specifications. The 2.10.5 DAG-run GET inherits `DAGID` through a local
parameter reference and uses reusable responses. In the 3.1.0 specs,
691 operations declare security. The 3.4.1 DAG-run GET declares OAuth2
and HTTP Bearer as separate alternatives. The 3.4.1 auth token POST
offers JSON and form-encoded requests. Plain text and NDJSON also occur.
The sampled corpus contains no path or operation server overrides,
operation parameter overrides, or explicit empty operation security lists.
The 3.4.0 and 3.4.1 specs contain recursive asset-expression schemas.
Reference siblings appear in both dialects, including 3.0 `nullable`
and 3.1 `default`. These checks establish structure, not full conformance.

### Parser and resource profile

Reuse PyYAML with a safe loader and reject duplicate keys, unsupported
tags, ambiguous scalar coercion, and recursive YAML aliases. Accept
one mapping-root document with supported `openapi` format and
mapping-shaped `info` and `paths`. Validate objects at use sites.
Preserve lexical response-code spelling and schema booleans where
supported. Defer added conformance-validation dependencies until needed.

Measure UTF-8 byte length before parsing. For event-based resource
accounting, count every scalar, including mapping keys, and every
mapping or sequence start as one node. Measure nesting by open mapping
and sequence count. Count alias events separately and bound expanded
nodes before materializing or traversing aliases. The stored sources
range from 5,343 to 552,557 bytes, from 374 to 39,007 event nodes,
and reach at most 13 open collections. No alias events were observed.
Owner-approved experimental profile values are 2 MiB of UTF-8, depth 64,
150,000 nodes, and zero alias expansion. These are configurable
limits recorded with the versioned parser configuration. Exceeding a
limit is a diagnosed parse failure. Raising a limit changes the profile
and requires regeneration under the new inputs.

### Operations and effective context

Emit one logical unit per recognized HTTP method and literal path in
stored source order. Track malformed operations, callbacks, webhooks, and
unsupported structures in coverage. For local Path Item references,
track occurrence and definition locations. Conflicting local and
referenced fields require review. Preserve authored evidence without
fabricating a merge.

| Context | Rule |
|---|---|
| Specification | Preserve title, format version, declared API version, tags, server declarations, and security. Keep documentation release independent. |
| Path and operation | Preserve literal path, method, optional operation ID, summaries, descriptions, tags, deprecation, declarations and their origins. |
| Parameters | Resolve wrappers before comparing exact name and location. Operation declarations replace matching path declarations. Keep authored order and report same-scope duplicates and missing template parameters. |
| Security | An explicit operation declaration replaces root security. An empty list clears it. An empty requirement object is an anonymous alternative. Retain alternative and combined requirements and their scopes. Path-local security is unsupported. |
| Servers | Prefer operation, path, then specification declarations. An absent or empty root list supplies the implicit root server. Preserve and diagnose an explicit lower-level empty list without inventing a server. Keep actual URL templates and variables. |

Emit common typed blocks for prose, servers, security, parameters,
request media variants, and status-specific responses. Keep requiredness,
descriptions, encodings, examples, headers, links, and schema pointers
where present. Preserve distinct media types and status keys. Summarize
types, fields, and composition without flattening schema alternatives.
Keep authored dialect-specific fields and siblings with diagnostics when
semantics are unsupported. Store original technical names. Match methods
case-insensitively and retain exact-case paths and operation IDs.

### Reference resolution and expansion

Resolve same-document JSON Pointers using a single percent decode,
then decode each pointer token with `~1` before `~0`. Traverse exact
object keys and valid array indices. Diagnose malformed escapes,
missing targets, incorrect target kinds, unsupported effective bases,
dynamic references, and non-pointer fragments. Never fetch external
references. Detect cycles with the current traversal stack. Repeated
targets in separate branches are valid. Retain occurrence location,
raw reference, and target locator where resolved.

Resolution and expansion have independent outcomes. A resolved reference
may remain unexpanded, including when the summary budget is exhausted.
Budget exhaustion is neither an unresolved reference nor an extraction
failure. Resolve wrapper chains with the experimental 16-hop ceiling.
Use one schema-reference hop and a 2,000-character schema summary budget
per operation. Expand in deterministic stored source order, counting
summary separators. Include a target summary at most once per operation.
Retain all reference names and pointers even when expansion stops.
Measure whether early references crowd out later evidence before adding
allocation rules. Resolve local references within supported semantics
and seek owner-reviewed dispositions for substantive unsupported content.

### Identity, passages, and audit

Scope operation identity to the specification resource, method, and
literal path. A missing or duplicate operation ID is diagnostic evidence.
Use occurrence and definition pointers as internal locators. Cite the
observed reference page and specification URL with a visible method and
path locator. Viewer-specific permalink conventions remain unverified.
Use versioned revision-based generation and the common 3,000-character
soft target and 6,000-character subdivision threshold. Split at safe
parameter, request-variant, or response boundaries. Repeat status and
media labels as inherited context where needed. Preserve intact display
blocks and account for both local and indexed length as for HTML.
Standalone component units are outside this stage.

Reconcile the 915 operation candidates for this snapshot against emitted
units and explicit dispositions. Report per-spec unit and chunk counts,
reference resolution and expansion outcomes, unsupported structures,
failures, duplicate or missing operations, and coverage exceptions.
Recompute the inventory for each effective corpus. Unused components
remain preserved in YAML and are accounted for without indexing units.

### Fixtures

| Input | Expected results |
|---|---|
| Stored 2.10.5 DAG-run GET | One operation with literal path, inherited `DAGID`, root server context, and resolved reusable responses. |
| Stored 3.4.1 DAG-run GET and PATCH | Two separate units, GET with alternative security schemes and PATCH with its own request and response evidence. |
| Stored 3.4.1 auth token POST | Distinct JSON and form variants in one operation and preserved status keys. |
| Stored recursive schemas and dialect siblings | Terminating expansion and retained cycle edge, with raw evidence and diagnostics for unsupported sibling semantics. |
| Synthetic parameter, server, and security overrides | Exact name/location replacement, operation server precedence, and explicit empty and anonymous security cases. |
| Synthetic escaped pointer and external reference | `A~1B~0C` resolves to `A/B~C`. External or malformed references yield diagnostics without fetches. A valid unexpanded target remains resolved. |
| Synthetic limits and oversized operation | Duplicate keys, alias expansion, and resource exhaustion are reported. Oversized passages retain status, media type, operation key, and deterministic local and indexed lengths. |

Run reduced fixtures twice and audit the effective corpus before initial
publication. The parser limits and summary behavior are experimental.
These samples establish neither full conformance nor viewer fragments.

## Approved retrieval provenance — 5.5.5.5

Reuse existing version-scoped source and revision identities. Qualify IDs
by source kind. Hash equality does not collapse distinct historical revisions
when source content returns from A to B to A. Reuse an extraction when the
same revision is observed again under the same extraction fingerprint.

Scope logical keys to source and unit type. Prefer an owning narrative
anchor, configuration group and option, qualified Python name and kind, or
literal method and path. Use a deterministic structural locator for fallback
and disambiguate collisions with diagnostics. Scope generated units to
revision and extraction fingerprint. Give each block one owner and a stable
locator and role. Give physical chunks ordered block slices and stable
ordinals. Preserve local and indexed lengths. Structural fallback keys can
shift across revisions, and stable keys alone do not prove semantic equivalence.

Fingerprint the output-affecting algorithm, parser versions, and canonical
configuration, including scalar, resource, reference, and chunk rules.
Record the relevant Git commit and whether the implementation contained
uncommitted changes as separate implementation provenance. These fields
do not determine reuse. Output-affecting implementation changes must
change the algorithm identity or another fingerprint input. Retain search
profiles separately from extraction profiles.

Distinguish structural parents, shared bodies, and references. Attribute
local evidence to its block, inherited context to its source declaration,
shared Python descriptions to their shared body and applicable symbols, and
expanded OpenAPI evidence to its occurrence and resolved target. Preserve
HTML DOM paths, ranges, anchors and aliases, and OpenAPI occurrence and
definition pointers. Record raw reference, target, resolution, expansion,
and effective declaration origin. Public citations use verified anchors or
page URLs. OpenAPI viewer operation fragments remain unverified.

Derive membership from existing acquisition observations. Generate a
specification revision once per profile and preserve every page association.
Select the primary citation by stable page ordering. Historical evaluations
pin the acquisition, published generation, extraction manifest fingerprint,
search profile, database text-search settings and version, query inputs,
dataset and judgment versions, split, and ranked unit and chunk keys.
An unavailable pinned generation must be reported explicitly.

Build candidates outside the acquisition advisory lock. Validate all required
outputs, including zero-chunk dispositions. Publish atomically by version,
coordinating with the version-specific acquisition lock and comparing both
the latest eligible acquisition and expected active generation. Readers pin
one acquisition/publication pair. Report pending when the latest eligible
acquisition lacks a publication. Keep the active generation for that
acquisition available while candidates build or fail.

Bind owner-reviewed exceptions to the source revision, extraction fingerprint,
locator, specific diagnostic and recovered evidence. Retain reason, reviewer,
and algorithm version. Require review again if relevant inputs change.
Retain completed revision extractions, historical generations, search profiles,
coverage diagnostics, and approved exceptions indefinitely initially.
Measure growth before designing automatic deletion or garbage collection.

| Example | Observed snapshot and citation evidence |
|---|---|
| Troubleshooting subsection | 3.4.1 acquisition 31, HTML revision 1813, `#how-to-investigate`, with inherited problem context. |
| Configuration entry | 3.4.1 acquisition 31, HTML revision 1710, `logging` and `remote_logging`, with verified section and configuration alias. |
| Python method | 3.0.6 acquisition 21, HTML revision 938, anchored `airflow.hooks.base.BaseHook.get_hook`. Label any shared description separately from the signature. |
| Release-note entry | 3.4.1 acquisition 31, HTML revision 1790, structural list item for the backfill fix mentioning `#77795`, with a `#bug-fixes` ancestor citation and separate subject release. |
| OpenAPI operation | 3.4.1 acquisition 31, resource 22 and revision 18, observed on HTML revision 1810. Cite the page and YAML for `PATCH /api/v2/dags/{dag_id}/dagRuns` and preserve request schema occurrence and target pointers. |

Step 5.5.5.6 implemented and deployed retrieval storage.

## Retrieval storage implementation — 5.5.5.6

The [schema](../../airflow/include/repository_intelligence/sql/documentation_retrieval_schema.sql)
follows the existing documentation and OpenAPI schema files. The
[database interface](../../airflow/include/repository_intelligence/retrieval_database.py)
uses a connection factory and can receive the existing Airflow PostgreSQL
hook's connection method. It does not invoke either extractor. The live
deployment and validation are recorded below.

### Data model and enforcement

- Extraction profiles retain an algorithm version, parser and version,
  configuration, and deterministic implementation digest. The digest is
  constructed from an explicit mapping of relevant relative paths to
  file bytes. A changed relevant implementation file changes reuse
  identity. Git commit and dirty state belong to attempts and are
  independent of the reuse fingerprint. When extraction is implemented,
  include its shared serializers and other output-affecting code in
  that manifest.
- A completed output references exactly one existing HTML or OpenAPI
  revision. Attempts and generation slots constrain profile kind.
  Insert output rows and seal the bundle in one transaction. A deferred
  constraint rejects any extraction committed without a sealed bundle and
  completed attempt. Terminal attempts, profiles, and completed evidence
  are immutable. A concurrent equivalent attempt records reuse. A
  different digest for the same revision/profile key fails the attempt.
- Units support structural ancestry and context-only records. Narrative
  units can retain subject release and date. Blocks have a single owner.
  Shared Python descriptions have an explicit association to each
  applicable symbol. Chunks reference ordered block slices, and a
  separate unit literal record preserves evidence across chunk boundaries.
  PostgreSQL checks slice bounds and local/shared attribution and computes
  indexed length. Sealing checks local-length accounting and whether
  searchable units have chunks. Typed JSONB holds display payloads and
  contextual provenance, including OpenAPI occurrence and definition
  pointers, effective declarations, and reference dispositions.
- Exact identifiers retain occurrence order, source locator, optional
  block, group context, and attribution as local, inherited, shared,
  or expanded-reference evidence. A native digest expression index
  narrows lookup, followed by case-sensitive equality on the original
  value. This bypasses B-tree key length constraints for long identifiers
  without accepting digest collisions as matches.
- The acquisition manifest and OpenAPI observations determine required
  revisions. Generation membership stores one reference per completed
  extraction. A trigger rejects foreign snapshot or profile members,
  incomplete membership, conflicting revisions of one specification in
  one snapshot, and unapproved substantive failures. Validation seals
  membership, output digests, coverage approval IDs, and the HTML audit.
  Coverage approvals bind to immutable diagnostic evidence and its
  extraction. Runtime owner identity verification remains an application
  responsibility. The initial implementation retains historical records.
- Evaluation runs pin a published generation and immutable search
  profile. A trigger rejects hits whose chunk is outside that generation.
  Query inputs, ranks, and runtime metadata are retained for replay.
  Ranking and materialized full-text vectors remain outside this step.

The database enforces relational identity, lifecycle transitions, evidence
immutability, and the admission checks above. The application assembles
deterministic digests, validates approval selection, and records the audit
and its conclusions. The extractor and its tests must substantiate DOM and
pointer semantics, prove coverage candidate reconciliation, and supply
the real whole-corpus audit before initial publication. Storage tests use
synthetic audit records. They do not measure real extraction quality.

### Citation history

The acquisition writer updates `documentation_documents.url` for an
existing document, independently of content hash or revision changes.
Existing processed manifest rows had no URL observation. The migration
adds `observed_url` at the acquisition-item level and captures the
document URL when that item becomes processed in the existing writer's
transaction. The trigger seals processed item evidence. Legacy rows stay
unknown, and citations expose that fact. There is no backfill from
current mutable metadata. OpenAPI resources already derive identity
from version and URL. The schema protects that identity and assembles
all observed page associations in stable document-path order.

### Publication and recovery

Workers hold a session advisory lock for an attempt or a building
generation. The worker row becomes visible only after ownership is
established. Recovery can fail an unfinished row only after acquiring
the corresponding lock. Age alone is insufficient. Interrupted output
transactions roll back and leave an attempt that can be recovered.
Validation and extraction run without the acquisition lock.

Promotion uses a separate `pg_try_advisory_xact_lock(741001, version_id)`
statement under READ COMMITTED before rechecking eligibility. The existing
acquisition writer holds the equivalent session lock through its
completion commit. The promotion transaction compares both the latest
eligible acquisition and expected active generation. The publication
trigger verifies lock ownership and candidate eligibility. Once a newer
acquisition becomes eligible, readers see pending until that acquisition
has a publication. Previously published generations remain addressable
for pinned replay.

### Reproduce isolated validation

Use a fresh PostgreSQL 16 database named `retrieval_storage_test` and
the existing Airflow image or an environment with the repository's
existing test dependencies. Set `RETRIEVAL_TEST_DSN` to that dedicated
database. From the `airflow` directory run:

```text
python -B -m pytest -p no:cacheprovider -q tests/test_retrieval_storage.py
```

The fixture verifies the name, version, and absence of public tables.
It applies the documentation, OpenAPI, and retrieval schemas and uses
synthetic sources only. It seeds one processed legacy observation before
the retrieval migration. Recovery tests close the owning connection and
test refusal while the session is still alive. Promotion tests exercise
the actual shared lock key, completing an acquisition while a candidate
is waiting to publish and racing candidates with the same expected
pointer. A separate case invokes the existing acquisition writer to
verify that two acquisitions of one unchanged revision retain their own
observed URLs.

On PostgreSQL 16.16, 44 storage cases passed. With the existing
synchronizer, checkpoint, GitHub retry, and pagination suites, 139
tests passed. Tests covered integrity and rollback,
determinism and reuse, coverage review, evidence attribution,
immutability, exact lookup, evaluation membership, concurrency,
interruption recovery, and historical replay. The existing
`repository_intelligence` database was not changed.

### Limitations before deployment

Legacy observed HTML URLs cannot be recovered from the current tables.
Historical API pages can still expose the specification URL and page
paths. Safe application write paths remain responsible for canonical
digest inputs and full locator and reference semantics. PostgreSQL owner
operations such as disabling triggers are outside the protections.
No full-corpus extractor audit, retrieval-quality evaluation, or
derived storage and latency sizing has run. Review the acquisition
association trigger and migration order before deployment.

### Deployment and baseline — December 11, 2026

Reviewed the SQL against PostgreSQL 16.16. It adds retrieval objects and
an installation marker, a nullable `observed_url` column and trigger on
acquisition items, and an identity-protection trigger on specification
resources. Existing documentation versions, acquisition runs and items,
document revisions, specification resources and revisions, and OpenAPI
observations support its foreign keys and views. The migration contains
no source-data update, historical URL backfill, table rewrite statement,
or destructive DDL. It runs in one transaction.

The original schema script was a one-time installation. Version 1 now
takes a transaction advisory lock and records a marker only after all
DDL succeeds. Replaying the same script with the marker present leaves
the installed schema and data unchanged. This is migration replay, not
schema drift repair. Catalog verification remains a separate check.

The predeployment custom-format backup is
`%TEMP%\ri-retrieval-predeploy-2026-12-11.dump` (89,391,826 bytes).
SHA-256 is
`313405d1c86b3f25bca2e88ec38e29490753a8be6a5d56d32b7a18911563a416`.
Verified the table of contents and decoded the archive with
`pg_restore --exit-on-error -f /dev/null`. Restored the local copy into
an isolated PostgreSQL 16 database named `retrieval_backup_check` with
`pg_restore --exit-on-error --no-owner --no-acl`.

The backup and deployment used the existing application database
container and noninteractive PostgreSQL tools:

```powershell
docker exec airflow_daa7a6-space-weather-db-1 pg_dump -w -Fc -U repository_intelligence -d repository_intelligence -f /tmp/ri-retrieval-predeploy-2026-12-11.dump
docker cp airflow_daa7a6-space-weather-db-1:/tmp/ri-retrieval-predeploy-2026-12-11.dump "$env:TEMP\ri-retrieval-predeploy-2026-12-11.dump"
docker cp airflow/include/repository_intelligence/sql/documentation_retrieval_schema.sql airflow_daa7a6-space-weather-db-1:/tmp/documentation_retrieval_schema.sql
docker exec airflow_daa7a6-space-weather-db-1 psql -X -w -v ON_ERROR_STOP=1 -U repository_intelligence -d repository_intelligence -f /tmp/documentation_retrieval_schema.sql
```

Before deployment there were 8 documentation versions, 1,813 documents,
1,813 HTML revisions, 14 OpenAPI resources, 14 OpenAPI revisions, 3,013
manifest items, and 18 OpenAPI observations. Acquisition status totals
were 10 OpenAPI-enabled successes, 1 success without OpenAPI, and 2
OpenAPI-enabled failures. Failed runs 26 and 32 processed 94 and 76
items respectively. There were no running acquisitions. The effective
snapshot IDs were 23, 22, 21, 20, 19, 18, 33, and 31 in ascending
release order, as recorded in the corpus inventory above.

Repository source counts were 1 repository, 3,731 issues, 17,554 pull
requests, 40,765 comments, and 3 synchronization checkpoints. Counts
and order-independent row digests over all 13 existing public tables,
the full acquisition status list, and the effective snapshots matched
immediately after migration, before the controlled acquisition. The
manifest comparison excluded the newly added nullable column and
checked its legacy nulls separately.

The deployed catalog matched the isolated test catalog, including 20
retrieval tables, 42 indexes, 12 sequences, and 3 views. Comparisons used
column definitions, 129 constraints, index definitions, 15 function
definitions, and 27 user-trigger definitions. Live replay preserved the original installation
marker and zero extraction, generation, and publication rows. Before the
controlled acquisition, all eight releases reported a selected
acquisition with a null generation, the storage representation of
pending. Existing rows had zero observed URLs.

The final migration added an isolated replay test with published data.
The storage and regression run passed 140 tests using the existing
Airflow image. The suite covered publication coordination without
creating retrieval fixtures in the live database.

The restored backup also provides a baseline for the 13 views in the
`analytics` schema. Definitions, row counts, and sorted row digests
matched the live database after deployment. The two views that expose
`open_age_days` and `days_since_update` derive those fields from
`CURRENT_TIMESTAMP`. The row digest comparison excluded those two
fields and still compared the complete view definitions. View counts were
14,100 comment summaries, 3,093 documentation activity rows, 924 error
signatures, 3,731 issue conversations, 924 issue exceptions, 11,310
issue labels, 3,731 issue lifecycle rows, 39 issue problem matches,
3,731 issue summaries, 3,731 issue version rows, 924 normalized
exceptions, 46 recurring errors, and 6 recurring problems.

Controlled acquisition used the existing Airflow DAG:

```powershell
docker exec airflow_daa7a6-scheduler-1 airflow dags trigger repository_intelligence_documentation --run-id retrieval-storage-deployment-stable-2026-12-11 --conf '{"versions":["stable"]}' --output json
```

Airflow resolved stable to Airflow 3.4.1 and opened acquisition 34 for
documentation version ID 28. During that run, `pg_locks` showed a
granted exclusive lock with `classid = 741001`, `objid = 28`, and
`objsubid = 2`. A separate READ COMMITTED transaction called
`pg_try_advisory_xact_lock(741001, 28)` and received false. That
transaction rolled back. The isolated tests exercised the actual
publication path against the same lock key.

Acquisition 34 completed successfully at 13:00:40 Eastern time, and
Airflow reported success for the named run. It processed all 240
manifest items and reused all 240 page revisions from acquisition 31.
There were zero new documents and zero new HTML revisions. The two
OpenAPI observations reused revisions 17 and 18 for the simple auth
manager and public REST API references. The 240 items had 240 distinct
observed URLs, zero missing URLs, zero outside the expected 3.4.1
source prefix, and zero mismatches with the corresponding document URL.
The transaction-level advisory lock was available after the run.

The controlled run changed only the intended effective snapshot:
Airflow 3.4.1 now selects acquisition 34. All other releases retained
their prior acquisitions. The eight selected snapshots still cover
1,813 pages and 14 OpenAPI specification revisions. Historical
acquisitions, manifest items, observation rows, and revisions matched
the restored predeployment backup. Existing document, specification
resource, and release identities also matched after excluding the
writer's expected last-seen or last-discovered timestamps.

The source and retrieval checks can be inspected with:

```sql
SELECT id, status, expected_documents, processed_documents,
       new_documents, new_revisions, unchanged_documents
FROM documentation_acquisition_runs WHERE id = 34;

SELECT acquisition_run_id, count(*) AS manifest_items,
       count(observed_url) AS observed_urls
FROM documentation_acquisition_items
GROUP BY acquisition_run_id ORDER BY acquisition_run_id;

SELECT package, version, acquisition_id,
       coalesce(generation_id::text, 'pending') AS retrieval
FROM retrieval_current_publication
ORDER BY package, version;

SELECT c.relkind, sum(pg_total_relation_size(c.oid)) AS bytes
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind IN ('r', 'S')
  AND c.relname LIKE 'retrieval_%'
GROUP BY c.relkind;
```

All eight releases still report pending retrieval. Every retrieval table
is empty except the installation marker. The deployed empty storage uses
491,520 bytes for retrieval tables including indexes and TOAST, plus
98,304 bytes for sequences, for a total of 589,824 bytes (576 KiB).
This excludes system catalog entries and the size of the existing
acquisition tables. Existing manifest rows still have no observed URLs.
The acquisition proves compatibility with the deployed schema. Retrieval
extraction, publication with real retrieval content, quality evaluation,
and populated storage sizing remain future work.

The hourly GitHub synchronization started independently at 13:00
Eastern time, overlapping the end of acquisition 34. A repeat analytics
comparison found unchanged definitions but new data in seven views.
Repository totals moved to 3,732 issues, 17,581 pull requests, and 40,777
comments. The pre-acquisition comparison had already established
unchanged analytics results after deployment. The concurrent GitHub
run changed GitHub-derived analytics and did not change the verified
historical documentation evidence. Its pull-request checkpoint showed
a failed state during inspection. This deployment did not intervene
in that scheduled workflow.

Storage deployment and post-deployment validation for step 5.5.5.6
are complete.
