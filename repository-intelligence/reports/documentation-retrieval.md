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

## Common extraction and chunk building — 5.5.5.7.1

The [common records](../../airflow/include/repository_intelligence/retrieval_extraction.py)
represent a source revision, ordered logical units, blocks and slices,
identifier occurrences, coverage diagnostics, and explicit shared-body
and literal evidence. The [chunk builder](../../airflow/include/repository_intelligence/retrieval_chunking.py)
accepts ordered units and source coverage, validates ancestry, single
local ownership, evidence references, and slice bounds, and returns
an extraction result. Use `ExtractionResult.to_storage_rows()` with
`RetrievalDatabase.complete_extraction()`. No schema revision is needed.
These modules use the Python standard library. They do not use database
connections, Airflow, network access, or ranking.

### Identity and configuration

`SourceIdentity.logical_key()` hashes structured source and semantic
components, or a structural locator when needed. A structural locator
may disambiguate a colliding semantic key. The identity preserves literal
paths and canonicalizes HTTP method spelling. Generated unit, block, and
chunk keys include revision and extraction fingerprint through their
parent key. DOM helpers encode same-tag sibling ordinals. Pointer helpers
escape JSON Pointer tokens and then encode the fragment. Logical keys do
not serve as source fragments.

The [identity helpers](../../airflow/include/repository_intelligence/retrieval_identity.py)
share canonical serialization and implementation fingerprint inputs with
storage. Supply an explicit manifest of output-affecting files, including
the applicable extractor and shared identity, contract, and chunking
modules. Hash sorted relative paths and file bytes. Files outside the
manifest do not affect reuse. Use the same
`ChunkPolicy.profile_config()` output when registering the profile and
its fingerprint. Git commit and dirty state remain attempt provenance.

### Passage rules

Local bodies of at most 6,000 Unicode characters stay whole. Longer bodies
prefer boundaries near 3,000 characters. Preserve source order and choose
the earlier valid boundary on ties. Keep short lead-ins with their next
block when the pair fits and merge a tail shorter than half the soft
target when it stays within the ceiling. The builder uses supplied complete
child boundaries for lists and tables, line boundaries for code, and
sentence-ending punctuation followed by whitespace as the fallback for
oversized paragraphs. Source-specific extractors can provide safer
paragraph boundaries. Unsplittable spans remain intact and receive a
coverage diagnostic identifying their character interval.

For example, a 6,001-character local projection made from two 3,000-character
blocks and their separator yields two chunks. An 8,400-character code block
with three 2,800-character lines yields three slices, preserving the
original display block and line terminators. A table continuation repeats
its header as inherited context. A literal spanning two code passages stays
searchable through its explicit unit-level projection.

Join ordered nonempty projections with one newline. Adjacent slices of
one block within a passage coalesce so they gain no extra separator. Count
characters in Python and PostgreSQL, including original line breaks and
inserted separators. Local length excludes inherited headings, repeated
table headers, shared bodies, and reference expansions. The final indexed
text orders inherited context and table headers first, then shared and
expanded evidence, then the local passage. Shared and expanded text occurs
in the first chunk only. Explicit identifiers and literals retain their
evidence and do not affect the passage budget. Context-only units and
fully excluded revisions may legitimately have zero chunks.

### Validation and remaining work

Run the synthetic chunking tests without a database:

```text
python -B -m pytest -p no:cacheprovider -q tests/test_retrieval_chunking.py
```

For the combined suite, set `RETRIEVAL_TEST_DSN` to the fresh isolated
PostgreSQL 16 database described above and run from the `airflow` directory:

```text
python -B -m pytest -p no:cacheprovider -q tests/test_retrieval_chunking.py tests/test_retrieval_storage.py tests/test_synchronizer.py tests/test_checkpoints.py tests/test_github_retry.py tests/test_github_pagination.py
```

The combined run passed 162 tests, including 21 common chunking cases and
one new database round trip. The round trip registered the exact common
fingerprint, sealed an extraction with a context-only parent, and compared
stored local and PostgreSQL-generated indexed lengths with the builder's
Unicode counts. The live database was not used.

Safe list, table, and other compound boundaries and exact literal candidates
must come from the source-specific extractors. This step does not infer
table cell semantics, parse HTML or YAML, resolve OpenAPI references, or
validate extraction quality across the real corpus. Limits still apply
to local passage text. Inherited and reference context can make final
indexed text longer. Corpus-wide coverage, storage sizing, generation
orchestration, and retrieval-quality evaluation remain pending.

## Narrative HTML extraction — 5.5.5.7.2

Use `extract_narrative_html(revision, html, title=...)` in
[retrieval_html.py](../../airflow/include/repository_intelligence/retrieval_html.py)
to turn one stored fragment into an extraction result. Register the
profile returned by `html_profile()` with the same implementation
manifest and chunk policy used to fingerprint the revision. Fingerprint
inputs record Beautiful Soup's version and the Python runtime version,
since the parser itself is the standard library's explicit
`html.parser`. Include both HTML modules and the common records,
identity, and chunk builder in that implementation manifest.

`HtmlDocument` indexes IDs, named anchors, and root-relative DOM paths
before filtering. It prefers a unique stored main container, then body,
then fragment. Paths use zero-based same-tag positions and distinct
text-node positions. A leaf coverage ledger claims nonblank text,
links, media, and known viewer markers once. Any residual candidate
gets an unexplained-content failure with a source locator. An unsupported
embed can have an additional diagnostic while the owning block retains
its fallback text. These diagnostics describe unsupported semantics
without assigning another body owner.

Explicit section ancestry takes precedence. A heading stack is scoped
to the surrounding container for loose headings. The extractor keeps
introductory prose, multiple top-level units, skipped heading levels,
and context-only parents with searchable children. Citation selection
uses unique observed IDs and adjacent empty aliases. A duplicate or
missing anchor falls back to a verified ancestor or the page. Heading
blocks supply inherited context without adding to measured local text.

[The block renderer](../../airflow/include/repository_intelligence/retrieval_html_blocks.py)
keeps ordered display data with link targets, image sources and
alternative text, list numbering, table cells and spans, captions,
quotations, and admonition types. Direct list items and simple table
rows supply safe chunk boundaries. Simple continuation chunks repeat
the header and caption prefix as context. Merged and irregular tables
stay intact. Code concatenates highlighted text runs and maps explicit
line breaks to newlines while preserving indentation and trailing
newlines. Explicit inline technical markup becomes a literal and exact
identifier. Complete code blocks get a unit literal so chunk splitting
does not break exact evidence. The language hint is recorded when the
markup supplies one.

The traversal exposes a specialized-region handler and the shared DOM
and block helpers. Configuration groups, Python-domain definitions and
autosummaries, versioned release-note sections, and recognized API
viewer markers get explicit deferred dispositions. General preambles
and surrounding prose remain narrative. The acquisition association
can later verify an API shell without changing the revision extraction.
Navigation exclusions require evidence. The observed pager has its
related-navigation label, next/previous links, and no substantive
visible body. A local table of contents is excluded only when every
link resolves uniquely to a matching heading and other text consists
of a recognized contents label. Descriptive body or link text survives
when those checks fail.

### Validation and limits

Read-only checks selected stored HTML from the latest successful
OpenAPI-enabled snapshots using the joins in the corpus investigation.
They covered Tasks, Troubleshooting, logging, landing, and documentation
reference pages for three releases. Each stored sample was extracted
twice and compared using canonical storage-row serialization.

| Release | Stored pages | Units | Chunks | Unexplained candidates |
|---|---:|---:|---:|---:|
| 2.10.5 | 9 | 39 | 34 | 0 |
| 3.0.6 | 10 | 41 | 35 | 0 |
| 3.4.1 | 10 | 60 | 53 | 0 |

The 3.4.1 Tasks page contains four Mermaid objects. Their fallback
paragraphs and asset paths were preserved. The external diagram content
was reported as unsupported and was not fetched. Deferred diagnostics
also cover the specialized regions encountered in the reference pages.
The targeted run does not substitute for the required whole-corpus
audit and cannot establish coverage of every HTML markup variant.

From `airflow`, run the reduced stored-shape and synthetic fixtures with
`python -B -m pytest -p no:cacheprovider -q tests/test_retrieval_html.py`.
The combined PostgreSQL 16 regression run used the isolated database
procedure above and included `test_retrieval_html.py`,
`test_retrieval_chunking.py`, `test_retrieval_storage.py`,
`test_synchronizer.py`, `test_checkpoints.py`, `test_github_retry.py`,
and `test_github_pagination.py`. All 181 tests passed. The narrative
storage test sealed a synthetic extraction and verified its heading
context, anchor, and exact identifier occurrence. The live database
was read only. No specialized extraction, publication, or ranking was
performed in this checkpoint.

## Configuration reference extraction — 5.5.5.7.3

The shared [HTML entry point](../../airflow/include/repository_intelligence/retrieval_html.py)
now dispatches bracketed configuration groups within `configurations-ref`.
The [configuration evidence helper](../../airflow/include/repository_intelligence/retrieval_html_configuration.py)
reads option keys, labelled fields, explicit version annotations, and
exact environment-variable occurrences. This changes the HTML algorithm
identity to `configuration-html-v2`. Include the configuration module
alongside the HTML renderer, traversal, and common modules in the
implementation fingerprint manifest.

Each group has a context-only configuration unit. Each recognized
option heading one level below its group owns one configuration unit,
using the exact group and option as semantic key components. Existing
section anchors and adjacent observed aliases use the shared citation
rules. Colliding keys retain separate structural identities and emit
an ambiguity diagnostic. Group introductions and unrecognized regions
keep their own narrative blocks. The same traversal claims each option
body once and passes its lists, tables, code, links, and admonitions to
the common block and passage builder. The group and heading labels
are inherited context.

Read direct definition terms and following values in source order.
Keep original labels and canonical roles, including an unknown role
with the authored label retained. An absent field has no row, a
label without a definition has no value and a malformed-label
diagnostic, and an explicitly empty definition has an empty value
record. `None`, `False`, and `""` remain literal text. Types,
defaults, examples, and allowed-values fields come from authored
content. Prose that describes choices remains searchable evidence.
The extractor does not infer a typed default or parse choices from prose.

Recognize singular and plural environment-variable labels.
Retain explicitly marked tokens with original case and source
locators. For simple unmarked values, accept a single uppercase token
or comma-delimited tokens with offsets in the normalized projection.
Unrecognized text remains in the field and receives a diagnostic
when it cannot be interpreted as an explicit variable. Marked variable
occurrences are attributed to the owning field block, and their exact
literal projections remain available. No variable is derived from an
option name. Explicit heading status and version directive text are
recorded separately from presence in other releases. Absence from a
release does not establish removal, renaming, or deprecation.

### Stored references and comparison

Select `document_path = 'configurations-ref'` using the effective corpus
query above. In a read-only transaction, load the selected HTML revisions
and extract each twice. Compare canonical storage rows. Independently
count bracketed group headings, their direct option sections, and marked
code occurrences in environment-variable fields against extracted units
and identifiers. The two chunk columns below distinguish option passages
from all passages, including narrative introductions.

| Release | Acquisition | Revision | Groups | Options | Env occurrences | Option chunks | Total chunks | Unsupported | Anchor diagnostics | Unexplained |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2.10.5 | 23 | 1482 | 19 | 360 | 326 | 360 | 368 | 0 | 0 | 0 |
| 2.11.0 | 22 | 1236 | 19 | 362 | 328 | 362 | 370 | 0 | 0 | 0 |
| 3.0.6 | 21 | 995 | 21 | 294 | 297 | 294 | 306 | 0 | 0 | 0 |
| 3.1.7 | 20 | 791 | 20 | 275 | 292 | 275 | 287 | 0 | 0 | 0 |
| 3.2.1 | 19 | 584 | 21 | 299 | 311 | 299 | 312 | 0 | 0 | 0 |
| 3.3.1 | 18 | 368 | 25 | 331 | 342 | 331 | 348 | 0 | 0 | 0 |
| 3.4.0 | 33 | 134 | 25 | 345 | 356 | 345 | 362 | 0 | 0 | 0 |
| 3.4.1 | 34 | 1710 | 25 | 346 | 357 | 346 | 363 | 0 | 0 | 0 |

All eight references matched the independent counts. Group units
produced no chunks. Representative documented values follow:

| Setting | Evidence in the stored references |
|---|---|
| `[logging] remote_logging` | Every sampled release shows type `string`, default `False`, `AIRFLOW__LOGGING__REMOTE_LOGGING`, and an added-in-2.0.0 note. The anchor is `remote-logging` and the alias is `config-logging-remote-logging`. |
| `[core] executor` | The 2.10.5 and 2.11.0 references list `SequentialExecutor` as the default. The six sampled 3.x references list `LocalExecutor`. All list `AIRFLOW__CORE__EXECUTOR`. |
| `[core] parallelism` | All list default `32`. The sampled 2.x references label the type `string`, and the sampled 3.x references label it `integer`. |
| `[database] sql_alchemy_conn` | All list the same SQLite default and the three explicit `AIRFLOW__DATABASE__SQL_ALCHEMY_CONN`, `_CMD`, and `_SECRET` forms. |
| `[logging] logging_level` | All list type `string`, default `INFO`, and `AIRFLOW__LOGGING__LOGGING_LEVEL`. |

These comparisons describe stored documentation. Runtime configuration
parsing, defaults, and transitions were not exercised.

### Validation and limits

Run `tests/test_retrieval_html_configuration.py` from the `airflow`
directory with `python -B -m pytest -p no:cacheprovider -q`. For
storage validation, use the existing isolated PostgreSQL 16 procedure
with `RETRIEVAL_TEST_DSN` set to a fresh test database. Include the
configuration, narrative, chunking, storage, synchronizer, checkpoint,
GitHub retry, and pagination test files. All 185 tests passed. The
storage case sealed a configuration result and verified a group-scoped
key, exact variable attribution, observed alias, explicitly empty
default, and context-only group.

Validation covers the eight configuration pages and synthetic malformed,
ambiguous, and oversize shapes. It does not establish whole-corpus
coverage. Nonstandard layouts without a recognizable group and option
boundary need explicit review. The live database was read only, and
no retrieval content was generated or published there.

## Python API extraction — 5.5.5.7.4

The [Python-domain helper](../../airflow/include/repository_intelligence/retrieval_html_python.py)
handles Sphinx `dl.py` definitions and explicit module sections through
the [shared HTML entry point](../../airflow/include/repository_intelligence/retrieval_html.py).
Register the `python-api-html-v3` profile with the Python helper and
shared HTML and extraction modules in the implementation manifest.
The deployed schema and storage API are unchanged.

### Ownership and identity

- Direct consecutive `dt` terms paired with their direct `dd`
  descriptions form a definition group. Use a qualified identifier from
  explicit signature markup or a compatible Sphinx definition ID.
  Module sections use an explicit matching `module-…` ID and heading.
  A term without qualified evidence can join a uniquely compatible
  explicit signature in the same direct description group. This groups
  signatures and does not create an additional exact qualified
  occurrence. Conflicting or unavailable evidence uses structural
  fallback and a diagnostic. The extractor never supplies a missing
  namespace from a file path or a containing class.
- Multiple signatures for one symbol share a symbol key and retain
  ordered signature blocks. Distinct symbols paired with one
  description reference a single context-only body owner. Search
  passages and identifier occurrences identify that evidence as shared.
  Literal records remain with their body owner. Nested symbols attach
  to the nearest containing Python symbol, and the enclosing description
  does not own their text.
- Keep the signature text as an ordered block, with observed parameter
  and return-annotation markup in metadata. Separate viewcode controls
  from the signature text and preserve their link labels, targets, and
  locators. Retain authored description fields, including parameters,
  returns, exceptions, unknown labels, and Python version annotations.
  The common block renderer preserves lists, tables, code, and
  admonitions in descriptions. Observed anchors and aliases remain
  separate from structural fallback keys.
- A local autosummary row can be excluded when it refers to a verified
  symbol and has no description or its plain description exactly
  matches the first local description paragraph. Descriptive links,
  structured content, unique summaries, other section links, and
  unresolved or cross-page rows remain. Ordinary narrative prose
  around definitions retains its own owner.

### Effective corpus verification

Use the effective snapshot CTE and HTML revision join above and filter
on `left(i.document_path, 5) = '_api/'`. Inspect Sphinx definition
classes and the direct child `dt` and `dd` groups with Beautiful Soup
in memory. Extract every selected page twice and compare canonical
storage rows. No live extraction rows were written.

| Release | API pages | Modules | Classes | Functions | Methods | Attributes | Properties | Exceptions | Data | Types |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2.10.5 | 114 | 114 | 79 | 82 | 394 | 444 | 65 | 54 | 113 | 0 |
| 2.11.0 | 114 | 114 | 80 | 82 | 393 | 446 | 64 | 54 | 114 | 0 |
| 3.0.6 | 67 | 67 | 46 | 56 | 105 | 147 | 8 | 51 | 52 | 0 |
| 3.1.7 | 67 | 67 | 44 | 58 | 91 | 144 | 8 | 47 | 53 | 0 |
| 3.2.1 | 68 | 68 | 46 | 72 | 88 | 135 | 10 | 28 | 60 | 1 |
| 3.3.1 | 77 | 77 | 58 | 90 | 112 | 164 | 16 | 31 | 73 | 2 |
| 3.4.0 | 80 | 80 | 60 | 97 | 123 | 175 | 21 | 34 | 81 | 2 |
| 3.4.1 | 80 | 80 | 60 | 97 | 123 | 175 | 21 | 34 | 82 | 2 |

| Release | Symbols | Context-only units (Python subset) | Qualified occurrences | All identifier occurrences | Chunks | Redundant rows excluded |
|---|---:|---:|---:|---:|---:|---:|
| 2.10.5 | 1,345 | 220 (60) | 1,346 | 1,941 | 1,384 | 123 |
| 2.11.0 | 1,347 | 220 (60) | 1,348 | 1,947 | 1,386 | 124 |
| 3.0.6 | 532 | 121 (28) | 532 | 924 | 561 | 56 |
| 3.1.7 | 512 | 120 (28) | 512 | 895 | 544 | 56 |
| 3.2.1 | 508 | 122 (28) | 508 | 888 | 542 | 63 |
| 3.3.1 | 623 | 138 (31) | 623 | 1,335 | 668 | 78 |
| 3.4.0 | 673 | 144 (31) | 673 | 1,422 | 723 | 86 |
| 3.4.1 | 674 | 144 (31) | 674 | 1,423 | 724 | 87 |

Each release had zero distinct-symbol shared-body relationships,
anchor diagnostics, unsupported structures, and unexplained coverage
candidates in these pages. Context-only and chunk counts include
narrative units on API pages. Qualified occurrences include repeat
explicit declarations. All identifiers also include exact inline code.

### Representative documented differences

| Release | `BaseHook.get_connection` | `BaseHook.get_hook` |
|---|---|---|
| 2.10.5 and 2.11.0 | Class method with `conn_id` and documented return type `airflow.models.connection.Connection`. | Class method with `conn_id`, returning the documented `BaseHook`. |
| 3.0.6 | Same extracted signature, parameter description, and return type. | Adds `hook_params=None`, described as `dict | None` for hook parameters. |
| 3.1.7 through 3.4.1 | No generated definition under this exact qualified identity in the selected API pages. | No generated definition under this exact qualified identity in the selected API pages. |

The extracted methods are children of the authored
`airflow.hooks.base.BaseHook` class. The 2.10.5 and 2.11.0 pages
both document two adjacent signatures for the nested
`airflow.decorators.base.TaskDecorator.__call__`, one taking a
callable and one with keyword-only options. The function
`airflow.decorators.task_group.task_group` also has two signatures
in both releases and one authored description. These overloads share
a symbol unit. The corpus scan did not find distinct symbols with
a shared description. Synthetic fixtures exercise that separate shape.
Presence, absence, and signature differences here describe the stored
generated documentation. They do not establish runtime changes.

### Tests and limitations

From `airflow`, run `python -B -m pytest -p no:cacheprovider -q
tests/test_retrieval_html_python.py` for synthetic definitions. With a
fresh isolated PostgreSQL 16 database and `RETRIEVAL_TEST_DSN` as
described above, add the configuration, narrative, chunking, storage,
synchronizer, checkpoint, GitHub retry, and pagination suites. All
193 tests passed. The PostgreSQL fixture verified two symbols pointing
to one stored description, with exact occurrences attributed to that
shared evidence. All 667 stored API pages and 6,214 Python symbols were
inspected in memory. Release-note and OpenAPI extraction and the initial
publication audit remain pending.

## Release-note extraction — 5.5.5.7.5

Accepted. The Git checkpoint covers the common extraction foundation
and the HTML extractors through release notes (5.5.5.7.1–5.5.5.7.5).

The [release-note handler](../../airflow/include/repository_intelligence/retrieval_html_release_notes.py)
uses the [shared HTML traversal](../../airflow/include/repository_intelligence/retrieval_html.py),
block renderer, and chunk builder. Include the handler and shared code
in the `release-notes-html-v4` implementation manifest. The existing
storage interface persists subject release, subject date, and typed
reference evidence without a schema change.

### Identity, boundaries, and coverage

The documentation release remains part of the source identity. Extract
the subject only from an explicit release heading. Accept observed
historical four-part versions and headings with a comma before the
parenthesized date. Explicit valid ISO dates and English month-day-year
dates normalize to ISO. A partial, invalid, or ambiguous date remains
unset and gets a diagnostic. An ambiguous subject boundary resets
subject context and retains the heading and its contents.

Release and category units provide context. Category detection uses
recognized labels and spelling variants, including the observed
`Docs only changes` and `Deprecations & Removals`. Retain the original
label and its category ancestry. Direct list items under a release or
category get independent units. A titled change owns its supporting
paragraphs, nested lists, code, and admonitions. Unheaded prose and
resource sections remain searchable as overview material. The common
renderer splits oversized direct items at safe child boundaries and
retains the compound display block. A structural key distinguishes
unanchored entries even when they share text and cite the same
verified ancestor fragment.

GitHub links with explicit issue or pull routes supply the repository
and kind. Text with an explicit issue or PR label supplies the kind.
Bare `#number` references remain untyped. Record the originating block,
source locator, and observed reference evidence. Code blocks retain
their exact literals and do not contribute GitHub mentions from code
comments. The scanner recognizes contiguous numeric references in
authored text. It does not reconstruct a number deliberately split
across markup. Inline code and other technical literals still use the
common projections.

### Effective corpus verification

Select `document_path = 'release_notes'` using the effective snapshot
CTE and HTML revision join above. Load stored HTML with a read-only
transaction and extract in memory. For each page, compare canonical
storage rows on two runs. Counts below are observations per documentation
source. Change entries include direct items and titled changes. Chunks
also include overview and surrounding narrative. Citation fallbacks
count expected unanchored list entries whose ancestor fragment is used.

| Documentation release | Pages | Subject releases | Categories | Direct entries | Titled changes | GitHub occurrences | Chunks | Citation fallbacks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2.10.5 | 1 | 72 | 304 | 7,858 | 236 | 6,166 | 8,130 | 7,858 |
| 2.11.0 | 1 | 73 | 309 | 7,879 | 240 | 6,198 | 8,155 | 7,879 |
| 3.0.6 | 1 | 35 | 153 | 2,515 | 84 | 2,854 | 2,618 | 2,515 |
| 3.1.7 | 1 | 43 | 184 | 3,082 | 107 | 3,659 | 3,214 | 3,082 |
| 3.2.1 | 1 | 46 | 198 | 3,471 | 134 | 4,199 | 3,630 | 3,471 |
| 3.3.1 | 1 | 50 | 214 | 4,198 | 147 | 5,124 | 4,370 | 4,198 |
| 3.4.0 | 1 | 52 | 223 | 4,945 | 179 | 5,926 | 5,149 | 4,945 |
| 3.4.1 | 1 | 53 | 227 | 5,111 | 179 | 6,099 | 5,315 | 5,111 |

All eight pages had zero duplicate anchors, ambiguous subject releases,
unsupported structures, and unexplained coverage candidates in the
extracted scope. The 2.10.5 bug-fix entries under `Significant Changes`
inherit both category levels. The 3.4.1 notes have a direct bug-fix
category with 101 entries. The 3.4.1 documentation also preserves the
3.4.0 subject and November 6 date for the titled “Task Loops” change,
its admonition, and its four bare GitHub numbers.

The corpus contains 40,365 change observations. Comparing the tuple of
subject release, category trail, title, and exact ordered local block
text produced 11,220 distinct text keys, of which 11,050 occur in
more than one documentation source. “Task Loops” is one exact repeat
between the 3.4.0 and 3.4.1 documentation. This comparison measures
repeated authored text. It does not give a count of distinct software
changes, and equivalent changes can be reworded or split. In retrieval
evaluation, group repeated historical observations as evidence of the
same documented change where the evidence supports that grouping. Count
distinct software changes only when independently established.

The volume of release-note chunks may dominate mixed-source results.
During retrieval implementation and evaluation, measure source-type
concentration and repeated historical hits. Use those findings to decide
whether source-type-aware ranking or result diversification is warranted.

### Exploratory recurring-problem reference overlap

Compare extracted numeric references with the Apache Airflow issue
and pull request numbers listed under investigations 14–18 in the
[recurring problems report](recurring-problems.md). For explicitly
linked references, consider only the Apache Airflow repository.
The following overlaps are all bare numbers in the release notes.
The associated kind in the recurring-problems report does not change
the extractor's untyped evidence.

| Family | Bare reference | Subject release | Documentation releases with the observation |
|---|---|---|---|
| Transaction reconnect | `#61943`, FAB auth manager and PendingRollbackError | 3.2.0 | 3.2.1, 3.3.1, 3.4.0, 3.4.1 |
| Transaction reconnect | `#70961`, trigger cleanup batching | 3.4.0 | 3.4.0, 3.4.1 |
| Transaction reconnect | `#75096`, caller-provided trigger cleanup session | 3.4.0 | 3.4.0, 3.4.1 |
| Serialization and downgrade | `#65688`, scheduler crash on downgrade | 3.2.2 | 3.3.1, 3.4.0, 3.4.1 |
| DAG version inflation | `#63871`, callable template-field serialization | 3.2.2 | 3.3.1, 3.4.0, 3.4.1 |

The listed missing-log-hostname and execution-timeout reference
numbers had no overlap. This check is limited to exact listed
numbers. It did not test other terms, linked PR lineage, or whether
a change resolved a reported problem.

### Reproduce validation

From `airflow`, run `python -B -m pytest -p no:cacheprovider -q
tests/test_retrieval_html_release_notes.py` for the synthetic fixtures.
For the combined run, use the isolated PostgreSQL 16 procedure and
include the release-note, Python API, configuration, narrative,
chunking, storage, synchronizer, checkpoint, GitHub retry, and pagination
test files. All 200 tests passed. The PostgreSQL fixture verified the
source release and distinct subject release, subject date, ancestor
citation, GitHub link kind, and inherited context after sealing.
No live storage writes, publication, OpenAPI extraction, or whole-corpus
HTML audit were performed.

## OpenAPI operation extraction — 5.5.5.7.6

The [operation extractor](../../airflow/include/repository_intelligence/retrieval_openapi.py)
emits common retrieval rows for one stored specification revision.
The [YAML loader](../../airflow/include/repository_intelligence/retrieval_openapi_yaml.py)
and [local reference resolver](../../airflow/include/repository_intelligence/retrieval_openapi_refs.py)
are independent of PostgreSQL, Airflow, and network access. Register
the `openapi-v1` fingerprint using all three modules and the common
extraction, identity, and chunking modules in the implementation manifest.

### Implementation decisions

- The safe loader checks UTF-8 bytes before parsing and counts
  collection depth and scalar and collection inputs before construction.
  Defaults are 2 MiB, depth 64, 150,000 nodes, and zero alias expansion.
  The versioned configuration can allow bounded nonrecursive alias
  expansion. Reject duplicate lexical keys, unsafe tags, and nonfinite
  numbers. Use JSON-compatible implicit scalars and preserve lexical
  mapping keys, including response codes.
- Create one unit for each recognized operation. Allocate identity
  from version-scoped specification resource, canonical method, and
  literal path. Keep occurrence and definition pointers distinct.
  Retain exact `operationId`, path, parameter, media, and reference
  occurrences. Derive server-qualified paths separately from literal
  paths. Explicit empty operation security overrides inheritance.
  Anonymous and combined security alternatives retain their authored
  shape. Parameter overrides compare exact name and location.
- Resolve local pointers once per authored reference with percent
  decoding followed by JSON Pointer token decoding. Record resolution,
  target kind, and expansion separately. Traverse wrapper chains up to
  16 hops. Expand a maximum of one schema hop using a shared
  2,000-character summary budget per operation in stored source order.
  Record cycle edges, budget truncation, and repeat use without
  downgrading successful resolution. Preserve exact reference text and
  resolved names even without a summary.
- Preserve authored schema compositions, request and response payload
  shapes, distinct media variants, examples, and defaults. Diagnose
  unsupported 3.0 reference siblings and unsupported schema bases.
  Retain the raw evidence for owner review. A 3.1 schema sibling remains
  authored schema content. Schema summaries are supporting projections
  inside operations. No standalone schema units are generated.
- The common builder retains structured blocks and splits at safe
  operation boundaries or prose boundaries. Inherited server, parameter,
  and security context stays separate from local evidence. Summaries
  are attributed as expanded references. Exact endpoint, example, and
  explicit Markdown code literals stay available at unit level.
- The specification URL comes from the observed resource identity.
  Associated page URLs and paths remain acquisition-scoped and are
  assembled by joining the existing observation records. The extractor
  does not fingerprint or persist the current page association set as
  revision identity. Operation pointers are internal locators.

### Effective corpus verification

Select the 14 YAML revisions through the effective snapshot query and
OpenAPI observation join recorded above. Run against a read-only
transaction. Independently use `yaml.safe_load` to enumerate literal
`paths`, recognized method keys, and authored `$ref` sites. Compare the
exact method/path set and the independent reference counts to the
extractor's output. Extract each revision twice and compare canonical
storage rows.

| Documentation release | Specification | Revision | Paths | Operations | Identifiers | Chunks | Resolved refs | Wrapper expansions | Schema summaries | Budget-limited uses | Cycle edges | Unsupported |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2.10.5 | Public | 16 | 62 | 89 | 3,789 | 89 | 701 | 525 | 180 | 2 | 0 | 4 |
| 2.11.0 | Public | 15 | 62 | 89 | 3,789 | 89 | 701 | 525 | 180 | 2 | 0 | 4 |
| 3.0.6 | Auth | 13 | 3 | 4 | 87 | 4 | 14 | 0 | 11 | 0 | 0 | 0 |
| 3.0.6 | Public | 14 | 72 | 99 | 3,744 | 99 | 615 | 0 | 306 | 2 | 0 | 0 |
| 3.1.7 | Auth | 11 | 3 | 4 | 95 | 4 | 16 | 0 | 11 | 0 | 0 | 0 |
| 3.1.7 | Public | 12 | 78 | 108 | 4,264 | 114 | 682 | 0 | 329 | 5 | 0 | 0 |
| 3.2.1 | Auth | 9 | 3 | 4 | 95 | 4 | 16 | 0 | 11 | 0 | 0 | 0 |
| 3.2.1 | Public | 10 | 79 | 110 | 4,384 | 121 | 701 | 0 | 337 | 1 | 0 | 0 |
| 3.3.1 | Auth | 7 | 3 | 4 | 95 | 4 | 16 | 0 | 11 | 0 | 0 | 0 |
| 3.3.1 | Public | 8 | 88 | 128 | 5,165 | 146 | 824 | 0 | 393 | 1 | 0 | 0 |
| 3.4.0 | Auth | 5 | 3 | 4 | 95 | 4 | 16 | 0 | 11 | 0 | 0 | 0 |
| 3.4.0 | Public | 6 | 94 | 134 | 5,753 | 153 | 971 | 0 | 412 | 2 | 3 | 0 |
| 3.4.1 | Auth | 17 | 3 | 4 | 95 | 4 | 16 | 0 | 11 | 0 | 0 | 0 |
| 3.4.1 | Public | 18 | 94 | 134 | 5,763 | 154 | 971 | 0 | 412 | 2 | 3 | 0 |
| Total | 14 | | 647 | 915 | 37,213 | 989 | 6,260 | 1,050 | 2,615 | 17 | 6 | 8 |

Every specification had zero extraction failures and unexplained
coverage candidates. Resolved references and cycle edges count authored
sites. Wrapper expansions, schema summary blocks, and budget-limited
uses count operation-level output, so the same authored reference can
appear in several operations. A partial summary counts as a summary
block and as a budget-limited use. The eight unsupported findings are
four substantive 3.0 `$ref` siblings in each historic public spec.
Their authored sibling evidence remains available and requires the
established disposition process before publication. Empty callback
maps are accounted for as intentional exclusions.

### Representative operations

- **2.10.5 GET `/dags/{dag_id}/dagRuns`.** The literal path remains
  distinct from `/api/v1/dags/{dag_id}/dagRuns`. The `dag_id`
  parameter is inherited from the path's `DAGID` reference, while
  `limit` and `offset` are operation-local.
- **3.0.6 POST `/api/v2/dags/{dag_id}/dagRuns`.** The explicit
  `trigger_dag_run` operation ID, OAuth security declaration,
  local path parameter, JSON request schema, and response variants
  remain separately attributable.
- **3.4.1 PATCH `/api/v2/dags/{dag_id}/dagRuns`.** The operation ID
  `bulk_dag_runs` retains its typed request and response references
  and separate OAuth2 and HTTP Bearer alternatives.
- **3.4.1 POST `/auth/token`.** The request retains JSON and
  form-encoded variants. The response includes the documented
  415 representation.
- **Recursive asset schemas.** The 3.4.0 and 3.4.1 public revisions
  retain resolved back edges involving `AssetExpressionAll` and
  `AssetExpressionAny`. The cycle record terminates expansion,
  preserving the authored pointers and composition.

### Validation and limits

From `airflow`, run `python -B -m pytest -p no:cacheprovider -q
tests/test_retrieval_openapi.py` for the 26 targeted cases. For the
combined suite, use the isolated PostgreSQL 16 procedure with
`RETRIEVAL_TEST_DSN`, adding the release-note, Python API,
configuration, narrative, chunking, storage, synchronizer, checkpoint,
GitHub retry, and pagination test files. All 227 tests passed. The
OpenAPI storage fixture sealed a synthetic operation and verified its
observed resource URL, two originating document associations, internal
operation locator, and inherited, local, and expanded evidence.

The checks do not establish full specification conformance or runtime
behavior. Callbacks, webhooks, external references, unsupported reference
bases, and opaque schema semantics remain outside initial extraction.
Schema summary budgets and source order need retrieval evaluation.
Whole-corpus generation, audit, and publication remain pending.

## Generation orchestration and persistence — 5.5.5.7.7

### Snapshot selection and reuse

`DocumentationCorpus.pin` reads one consistent acquisition ledger view
under read-only REPEATABLE READ. An exact release defaults to its latest
successful acquisition that includes OpenAPI. An explicit acquisition ID
pins an eligible historical acquisition for that release. `stable` selects
the highest numeric release with an eligible stored acquisition for the
package. It makes no external release lookup. The pin records one HTML
revision per acquisition item, one observed specification revision per
OpenAPI resource, and the observed page associations. It rejects missing
or conflicting membership. The builder reads individual revision bodies
by pinned revision, source, version, and recorded content hash. It uses
the stable document path for HTML title fallback because the source table
title can change.

The HTML and OpenAPI profiles include the parser and extraction settings
and the digest of the corresponding implementation files. Common identity,
representation, chunking, and orchestration files affect both profiles.
An extractor-specific change affects only that source kind. Git commit
and relevant dirty state are build and attempt provenance. They are
separate from reuse inputs. The builder obtains them from the checkout or
requires both explicit values when the runtime mount lacks Git metadata.

### Transactions, ownership, and coverage

One builder per release holds a session advisory lock in namespace
`741005`. That lock leaves existing acquisition and publication coordination
in namespace `741001` available. Generation worker ownership uses
`741003` and extraction worker ownership uses `741002`. Recovery acquires
the corresponding released ownership lock before failing interrupted work.
Elapsed time plays no role. A failed attempt retains error evidence and a
retry can reuse bundles already sealed in earlier transactions. Each new
bundle writes its units, blocks, chunks, identifiers, and diagnostics and
completes the attempt in one transaction.

Membership insertion and the build manifest commit together. The writer
compares proposed members against the expected revision view, profile,
and completed output. The digest covers ordered member identities and
output digests, profile fingerprints, the pinned acquisition, and observed
viewer associations. Timings and Git metadata sit alongside the digest
inputs. The existing building-to-validated transition retains the build
record and applies its separate validation checks. The active publication
pointer and publication history distinguish active and previously published
generations. Identical build requests reuse the assembled generation.

Viewer markers remain in the revision extraction diagnostics. The
manifest records whether the pinned acquisition associates such a page
with a specification that yielded searchable operations. A later
acquisition can change the association while reusing both revision
extractions. Viewer evidence and substantive OpenAPI findings remain
available for coverage remediation. The eight historical OpenAPI 3.0
reference-sibling findings remain subject to explicit review.

The unscheduled Airflow DAG
`repository_intelligence_retrieval_generation` uses the existing
`repository_intelligence_db` connection and a single build task for
`apache-airflow`. It accepts `release`, optional `acquisition_id`, and
the two provenance parameters for mounts without Git metadata. Its
construction path leaves complete builds in `building` and reports
extraction, reuse, recovery, and coverage counts. Validation and
publication are separate operations.

### Reproduce isolated validation

Use the dedicated PostgreSQL 16 database procedure above and point
`RETRIEVAL_TEST_DSN` at that test database. From `airflow`, run:

```sh
python -B -m pytest -p no:cacheprovider -q -s tests/test_retrieval_storage.py -k generation_end_to_end
python -B -m pytest -p no:cacheprovider -q \
  tests/test_retrieval_generation.py tests/test_retrieval_openapi.py \
  tests/test_retrieval_html_release_notes.py tests/test_retrieval_html_python.py \
  tests/test_retrieval_html_configuration.py tests/test_retrieval_html.py \
  tests/test_retrieval_chunking.py tests/test_retrieval_storage.py \
  tests/test_synchronizer.py tests/test_checkpoints.py \
  tests/test_github_retry.py tests/test_github_pagination.py
```

The combined run passed **239 tests**. The new cases exercised acquisition
pinning, stable selection, HTML and OpenAPI dispatch, changing viewer
associations, selective invalidation, partial failure, ownership release,
concurrent builders, transactional rollback, manifest determinism,
membership rejection, preserved coverage blockers, and Airflow parsing
and parameter validation.

### Measured workload

The synthetic workload used two HTML revisions and one OpenAPI revision
observed through two pages. Each generation had three members. One
fixture viewer and one substantive OpenAPI reference-sibling finding
remained recorded, with zero approved exceptions. Current publication
remained pending.

| Acquisition | Extracted | Reused | Extraction | Bundle persistence | Retrieval relation bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before first build | | | | | 491,520 |
| Initial | 3 | 0 | 63.37 ms | 34.10 ms | 843,776 |
| Unchanged | 0 | 3 | 0 ms | 0 ms | 843,776 |
| One changed HTML revision | 1 | 2 | 0.43 ms | 6.07 ms | 843,776 |

Extraction time measures extractor calls. Persistence time measures
bundle writes through commit. Both exclude manifest assembly, connection
setup, and conversion to storage rows. Relation totals include indexes
and TOAST. PostgreSQL had allocated capacity for the additional rows in
the unchanged and changed builds. This fixture establishes selective
reuse and recovery behavior. Whole-corpus duration, storage growth, and
coverage disposition remain unmeasured. The DAG was parsed in the
existing Airflow runtime image and the builder ran against the isolated
database.

## Whole-corpus extraction audit — 5.5.5.7.8

The owner accepted generation orchestration before the live audit. The
[detailed audit](documentation-retrieval-audit.md) records the pinned
snapshots, execution and query procedures, quantitative results, and
coverage evidence for the next review.

Eight sequential builds assembled all 1,813 HTML and 14 OpenAPI
revisions into 65,958 units and 62,082 chunks. The successful Airflow
tasks took 313.47 seconds in total. The retrieval relations occupied
416,980,992 bytes after the builds. A same-snapshot repeat returned
the original 3.4.1 generation and digest with unchanged bundle and
attempt counts.

Coverage review remains open for 227 tab labels, 26 embedded objects,
14 viewer shells with confirmed same-snapshot OpenAPI associations, and
eight historical OpenAPI 3.0 reference-sibling findings. The audit found
zero failed coverage records, missing members, unexplained candidates,
or searchable units without chunks. Publication selection remains pending
for all eight releases.

## Coverage remediation and successor generations — 5.5.5.7.9.2

The [detailed audit](documentation-retrieval-audit.md) records the
approved dispositions, tests, reproducible comparisons, and successor
provenance. The HTML profile now preserves instructional tab bindings
and visual-only diagram limitations. The OpenAPI profile keeps ignored
3.0 sibling values in authored evidence and excludes them from effective
schema projections. The versioned assembly policy accounts for empty
viewer shells only with complete pinned operation coverage.

Generations 9–16 rebuilt all 1,827 revision bundles in 313.13 seconds of
Airflow task time. Each generation has the same source membership as
its original. The successors have 66,053 units and 62,178 chunks.
Identifier and literal occurrence multisets matched exactly. All 275
original findings have verified dispositions, including the 14 viewer
exclusions recorded in the manifests. The live retrieval relations now
occupy 830,857,216 bytes with both sets retained.

The complete isolated regression suite yielded 296 passes and one
failure in the unchanged example retry assertion for the documentation
acquisition DAG. The remediation and psycopg2 adapter tests passed.
No successor was validated or published. The existing PostgreSQL
validation guard still checks raw extraction findings and must be
reconciled with generation-scoped viewer dispositions during final
validation.

## Final coverage audit and validated successors — 5.5.5.7.9.3

The [final audit](documentation-retrieval-audit.md) documents the retry
test correction, verified pre-migration backup, repeatable PostgreSQL
migration, and sealed validation results. The complete isolated regression
suite passed 303 tests. The stale retry check had read DAG defaults
instead of enforcing the effective task policy.

PostgreSQL now derives and verifies each viewer exclusion against the
exact generation, pinned acquisition item, source and specification
revisions, diagnostic digest, assembly policy, and complete operation
coverage. The raw HTML diagnostics remain immutable, and the validation
guard seals the matching exclusion evidence.

Successors 9–16 were validated after all 1,827 pinned revisions,
915 OpenAPI operations, 275 original findings, 14 viewer exclusions,
and 26 visual-only diagram limitations were reconciled. The original
eight generations and their manifests remain intact. No generation has
been published. Retrieval continues to report pending for all eight
releases.

## Initial generation publication — 5.5.5.7.10

On December 11, 2026, live preflight matched all eight validated
successors to their latest eligible acquisitions. All eight selection
rows initially returned the pinned acquisition and a null active
generation. The preflight matched the stored profile fingerprints
and `snapshot-viewer-coverage-v2` policy, recomputed the build and
validation digests, and compared the 14 sealed viewer exclusions to
the PostgreSQL verification view. The generation validation and
membership guards were enabled and the migration definitions matched
the verified deployment digests. No acquisition had been superseded.

Publication called `RetrievalDatabase.publish(version_id, candidate_id, None)`
once per release, using the existing Airflow retrieval PostgreSQL hook
in the scheduler runtime. The command repeated preflight before the
first write, checked the exact selection before each call, and stopped
the sequence on any result other than `published`. The interface used
one transaction per release, acquiring the same version-specific
advisory lock as acquisition and checking the latest eligible
snapshot and expected active generation under that lock. It committed
the pointer and initial generation timestamp together.

| Release | Version ID | Acquisition | Generation | First published (EST) | Validation manifest digest | HTML | OpenAPI | Units | Chunks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | 21 | 23 | 9 | 18:52:50.865107 | `7b0765d375bc2cfde40322678c900ca9cd8535169a9ea3b08fff6b11d69011ab` | 246 | 1 | 11819 | 11179 |
| 2.11.0 | 20 | 22 | 10 | 18:52:50.897552 | `3f9f0df00380ab475a6c9a0bac9456e556155f5ef5ac7a5a472dad4cb9be6148` | 246 | 1 | 11859 | 11213 |
| 3.0.6 | 19 | 21 | 11 | 18:52:50.930314 | `66d715f1505772a125ee4cb3771659bc604f4cface23f921be781827b9a60b6a` | 197 | 2 | 5086 | 4712 |
| 3.1.7 | 18 | 20 | 12 | 18:52:50.967478 | `f5c3e4dfe45902af794c990f9d2929b239e6dce951816158852e01200935299e` | 204 | 2 | 5812 | 5405 |
| 3.2.1 | 17 | 19 | 13 | 18:52:51.017019 | `03a0203fc7e11594be294520fd3e7553d4460835a0e5d81985e72a669be5e944` | 209 | 2 | 6430 | 6003 |
| 3.3.1 | 16 | 18 | 14 | 18:52:51.051202 | `1ffc9b6f8248584a31e55aea3d780e1417a0e2f434ef03d48c09198d2a3de28b` | 231 | 2 | 7595 | 7141 |
| 3.4.0 | 5 | 33 | 15 | 18:52:51.081768 | `749cf66fcb4c3bfc8b495c0df0305ee716acf67dd5c6f0c58dc7c063c1f11c6b` | 240 | 2 | 8637 | 8176 |
| 3.4.1 | 28 | 34 | 16 | 18:52:51.112486 | `0963ebe6ea3b4cc2453d6b46128dbea9fd6c7c6d832457c1aafe44a5889ee18f` | 240 | 2 | 8815 | 8349 |

Each selection row now returns the intended acquisition and generation,
indicating **ready**. Active coverage has zero missing members.
The published memberships reconcile to **1,827 revisions, 66,053 units,
and 62,178 chunks**. All sixteen build and validation records retained
their original digests. Original generations 1–8 remain in building
state with no publication timestamps. The source ledger, four profiles,
3,654 extraction attempts, 3,654 extraction bundles, 3,654 generation
memberships, and 364,444 raw coverage rows matched their prepublication
counts and content checksums. The coverage-exception table remains empty.

A controlled second request for Airflow 3.4.1 repeated the same candidate
and original expected-active value. It returned `published` and preserved
both timestamp fields at **December 11, 2026, 18:52:51.112486 EST**.
This checks retry after a successful write with the initial request's
comparison value, as when a caller misses the first response.

### Isolated verification and reproduction

The combined test suite passed **305 tests** on isolated PostgreSQL 16
using the existing runtime and the test invocation above. The existing
compare-and-swap integration test already checks acquisition lock
coordination, stale snapshots, concurrent candidates, and active
generation comparison. The new tests reject building and failed
generations and inject an interruption between writing the active
pointer and writing the first publication timestamp. A reader on a
separate connection sees pending during the interrupted transaction,
rollback leaves no pointer or timestamp, and the successful retry
publishes both. Repeating the successful request preserves both
timestamps and the sealed validation evidence.

The live command used the scheduler container and the existing
operational connection. The Python calls below show the publication
sequence. Before invoking them, repeat the preflight against the
published mapping and expected starting state. Each call checks for
supersession again inside its transaction.

```python
from airflow.models.connection import Connection
from dags.repository_intelligence_retrieval_generation import RetrievalPostgresHook
from include.repository_intelligence.retrieval_database import RetrievalDatabase

connection = Connection.get_connection_from_secrets("repository_intelligence_db")
hook = RetrievalPostgresHook(postgres_conn_id="repository_intelligence_db", connection=connection)
db = RetrievalDatabase(hook.get_conn)
for version_id, candidate_id in ((21, 9), (20, 10), (19, 11), (18, 12),
                                 (17, 13), (16, 14), (5, 15), (28, 16)):
    state = db.publish(version_id, candidate_id, None)
    if state != "published":
        raise RuntimeError(f"Stop before the next release: generation {candidate_id}: {state}")
```

The Python was passed on standard input to
`docker exec -i airflow_daa7a6-scheduler-1 python -u -`.
The repeat called `db.publish(28, 16, None)` and compared
`retrieval_publication.published_at` and
`retrieval_generation.first_published_at` before and after.
Use the final audit's checks for validation digests, profile
fingerprints, generation evidence, and row-content checksums.
Use these read-only queries for publication state and counts.

```sql
SET LOCAL timezone = 'America/New_York';
WITH units AS (SELECT extraction_id,count(*) AS n FROM retrieval_unit GROUP BY 1),
     chunks AS (SELECT extraction_id,count(*) AS n FROM retrieval_chunk GROUP BY 1)
SELECT c.version, c.version_id, c.acquisition_id, c.generation_id, g.status,
       p.published_at, g.first_published_at, g.manifest_digest,
       count(*) FILTER (WHERE e.html_revision_id IS NOT NULL) AS html,
       count(*) FILTER (WHERE e.openapi_revision_id IS NOT NULL) AS openapi,
       sum(coalesce(u.n,0)) AS units, sum(coalesce(k.n,0)) AS chunks
FROM retrieval_current_publication c JOIN retrieval_publication p USING (version_id,generation_id)
JOIN retrieval_generation g ON g.id=p.generation_id AND g.acquisition_id=c.acquisition_id
JOIN retrieval_generation_member m ON m.generation_id=g.id JOIN retrieval_extraction e ON e.id=m.extraction_id
LEFT JOIN units u ON u.extraction_id=e.id LEFT JOIN chunks k ON k.extraction_id=e.id
WHERE c.package='apache-airflow'
GROUP BY c.version,c.version_id,c.acquisition_id,c.generation_id,g.status,
         p.published_at,g.first_published_at,g.manifest_digest
ORDER BY string_to_array(c.version,'.')::int[];

SELECT count(*) AS missing FROM retrieval_generation_coverage c JOIN retrieval_publication p USING(generation_id)
WHERE NOT c.included;
SELECT count(*) AS active_pointers FROM retrieval_publication;
SELECT version,acquisition_id,generation_id FROM retrieval_current_publication
WHERE package='apache-airflow' ORDER BY string_to_array(version,'.')::int[];
```

Snapshot selection is live. PostgreSQL full-text search and ranking
remain separate implementation steps.
