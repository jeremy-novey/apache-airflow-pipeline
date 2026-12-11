# Repository Intelligence Pipeline — Roadmap

## Project objective

Build an automated repository intelligence platform that transforms
open-source repository activity and versioned technical documentation
into actionable engineering and documentation insights.

Apache Airflow (`apache/airflow`) serves as the initial target repository.

The platform should demonstrate capabilities in:

- Data engineering.
- Workflow orchestration.
- API integration.
- Incremental data synchronization.
- Relational data modeling.
- Technical documentation analysis.
- Information retrieval.
- Evidence-based prioritization.
- Automated reporting.
- Data visualization.
- AI-assisted analysis where justified.

## Current status

- Branch: `repository-intelligence`
- Implementation checkpoint: `86bdddd`
- Completed through milestone 5.5.4.
- Current milestone: 5.5.5 — Searchable documentation retrieval.
- Steps 5.5.5.1 through 5.5.5.6 are complete. Retrieval storage is deployed
  and validated. Step 5.5.5.7 covers deterministic chunk generation.
- Development environment: local Airflow and PostgreSQL.
- External AI dependencies: none.

## Milestone overview

| Milestone | Objective | Status |
|---|---|---|
| 1 | Project foundation and infrastructure | Complete |
| 2 | GitHub data acquisition | Complete |
| 3 | Incremental synchronization and operational reliability | Complete |
| 4 | Analytical data layer | Complete |
| 5.1–5.4 | Repository health and recurring problem analysis | Complete |
| 5.5 | Documentation gap detection | In progress |
| 5.6 | Documentation opportunity prioritization | Planned |
| 5.7 | Automated analytical reporting | Planned |
| 5.8 | Visualization and portfolio presentation | Planned |

## Completed capabilities

### Repository acquisition and synchronization

- GitHub issues, pull requests, and comments.
- Persistent repository metadata.
- Incremental synchronization checkpoints.
- Hourly repository synchronization.
- Initial 365-day analytical coverage window.
- Local PostgreSQL persistence.
- Airflow orchestration.

### Repository analysis

- Analytical database views.
- Repository health measurements.
- Issue and pull request analysis.
- Exception analysis.
- Version analysis.
- Recurring problem identification.
- Evidence-based problem grouping.
- Historical analytical reports.

### Documentation acquisition

- Published documentation discovery.
- Stable-release resolution.
- Explicit release acquisition.
- Historical documentation coverage.
- HTML and plain text extraction.
- Swagger UI and Redoc specification discovery.
- OpenAPI YAML acquisition.
- Content revision tracking.
- Complete acquisition snapshots.
- Transactional persistence.
- Version-specific advisory locking.
- Automatic interruption recovery.

### Documentation corpus baseline

As of December 11, 2026:

| Metric | Value |
|---|---:|
| Airflow releases | 8 |
| Versioned documentation pages | 1,813 |
| Versioned OpenAPI specifications | 14 |
| Search-index manifest coverage | 100% |
| Missing document revisions | 0 |
| Empty document revisions | 0 |
| Missing OpenAPI revisions | 0 |
| Invalid OpenAPI revisions under implemented checks | 0 |
| Uncompressed content | Approximately 60 MiB |
| Physical PostgreSQL storage | Approximately 24 MiB |

These measurements are historical checkpoints, not permanent
expectations. Update current measurements through reproducible queries.

See `reports/documentation-corpus.md` for acquisition methodology,
validation evidence, and limitations.

## Milestone 5.5 — Documentation gap detection

### 5.5.1 — Define documentation gap criteria

Status: Complete

Define classifications for missing, incomplete, incorrect, outdated,
difficult-to-discover, unclear, insufficiently actionable, and fragmented
documentation.

Distinguish documentation deficiencies from software defects and
insufficient evidence.

Maintain validation status separately from gap classification.

### 5.5.2 — Identify documentation sources and versioning strategy

Status: Complete

- Select published documentation as the primary evidence source.
- Resolve stable aliases to explicit release versions.
- Identify historical releases relevant to observed problems.
- Preserve exact version identity.
- Recognize independently versioned provider documentation.
- Avoid silent substitution between release versions.

### 5.5.3 — Acquire documentation corpus

Status: Complete

- Discover documents through published search indexes.
- Extract primary HTML content.
- Preserve preliminary plain text.
- Acquire dynamically rendered OpenAPI specifications.
- Validate acquisition across historical releases.

### 5.5.4 — Implement storage and metadata

Status: Complete

- Establish versioned document identity.
- Preserve content revisions.
- Track acquisition manifests and observations.
- Store OpenAPI resources and revisions.
- Enforce transactional integrity.
- Prevent concurrent same-version acquisitions.
- Recover abandoned acquisitions.
- Validate complete successful snapshots.

Implementation checkpoint: `86bdddd`.

Detailed evidence: `reports/documentation-corpus.md`.

### 5.5.5 — Implement searchable documentation retrieval

Status: In progress

Objective:

Transform the acquired documentation corpus into a searchable,
version-aware evidence source suitable for documentation gap analysis.

#### Proposed implementation sequence

1. 5.5.5.1 — Inspect representative corpus structures. Complete.
2. 5.5.5.2 — Define retrieval units and requirements. Complete and approved.
3. 5.5.5.3 — Design structure-aware document chunking. Complete and approved.
4. 5.5.5.4 — Design OpenAPI extraction. Complete and approved.
5. 5.5.5.5 — Finalize retrieval provenance. Complete and approved.
6. 5.5.5.6 — Design and implement retrieval storage. Deployed and validated.
7. 5.5.5.7 — Implement deterministic chunk generation. In progress.
   - 5.5.5.7.1 — Common extraction contract and deterministic chunk builder.
     Complete and accepted.
   - 5.5.5.7.2 — Narrative HTML extraction. Complete and accepted.
   - 5.5.5.7.3 — Configuration reference extraction. Complete and accepted.
   - 5.5.5.7.4 — Python API extraction. Complete and accepted.
   - 5.5.5.7.5 — Release-note extraction. Complete and accepted.
   - 5.5.5.7.6 — OpenAPI operation extraction. Next.
   - Remaining work also includes revision generation and the full effective
     HTML audit before initial publication.
8. Implement PostgreSQL full-text search.
9. Evaluate technical identifier and exact error-message matching.
10. Implement version-aware retrieval queries.
11. Establish a reproducible retrieval evaluation dataset.
12. Measure baseline retrieval quality.
13. Refine retrieval based on observed failures.
14. Preserve implementation decisions and evaluation results.

The exact implementation sequence may change based on findings.
Approve significant architectural changes before implementation.

See [the retrieval report](reports/documentation-retrieval.md) for the
approved design, experimental settings, and evaluation targets.

#### Required capabilities

- Documentation package filtering.
- Exact release-version filtering.
- Section-level retrieval.
- Heading hierarchy preservation.
- Source URL and section anchor preservation.
- Content revision provenance.
- Technical identifier matching.
- Configuration identifier matching.
- Error-message matching.
- Code example retrieval.
- Structured OpenAPI operation retrieval.
- Reproducible relevance evaluation.
- Atomic publication of complete, validated retrieval generations.
- Extraction coverage accounting and separate development and held-out
  evaluation queries.
- Whole-corpus HTML extraction audit before initial publication.

#### Architectural constraints

- Use the latest successful OpenAPI-enabled acquisition for each
  documentation version.
- Do not expose incomplete acquisition snapshots as complete corpora.
- Preserve the original acquired content.
- Keep retrieval representations reproducible.
- Prefer existing PostgreSQL infrastructure.
- Establish a deterministic baseline before introducing embeddings.
- Avoid external AI services unless their benefit is demonstrated.

#### Completion criteria

- Retrieval units can be generated reproducibly.
- Retrieval units reference their original content revisions.
- Search results preserve documentation version and source provenance.
- Historical releases can be searched independently.
- Technical search behavior has been evaluated.
- OpenAPI content is meaningfully searchable.
- Representative retrieval queries have documented relevance judgments.
- Retrieval limitations are identified and preserved.
- Significant implementation behavior has retained regression coverage.
- Findings and reproducible queries are committed to the repository.

### 5.5.6 — Match recurring problems to documentation

Status: Planned

Connect recurring repository problems to potentially relevant
documentation sections.

Initial evaluation families:

| Problem family | Previously analyzed issues |
|---|---:|
| Missing log hostname | 8 |
| Transaction reconnection and PendingRollbackError | 7 |
| Serialization and downgrade problems | 3 |
| Execution timeout behavior | 13 |
| DAG version inflation | 3 |
| Total | 34 |

The original analysis included 314 associated comments.

These families provide an initial evaluation dataset rather than an
exhaustive representation of Airflow problems.

Expected capabilities:

- Extract problem-specific terminology.
- Identify affected versions.
- Construct reproducible retrieval queries.
- Rank potentially relevant documentation.
- Preserve issue and documentation evidence.
- Identify insufficient source coverage.
- Distinguish retrieval failures from absent documentation.

### 5.5.7 — Assess documentation adequacy

Status: Planned

Evaluate whether retrieved documentation adequately addresses the
associated problem.

Assessment dimensions:

- Existence.
- Accuracy.
- Completeness.
- Version applicability.
- Discoverability.
- Clarity.
- Actionability.
- Fragmentation.

An assessment should identify:

- The observed user problem.
- Supporting repository evidence.
- Relevant documentation evidence.
- A specific discrepancy, if one exists.
- Applicable software versions.
- A concrete documentation improvement.

A software defect alone is not evidence of a documentation gap.

### 5.5.8 — Validate candidate documentation gaps

Status: Planned

Establish a repeatable validation process for candidate findings.

Validation should consider:

- Exact release applicability.
- Related documentation sections.
- Relevant provider documentation.
- Issue discussion and resolution.
- Pull request evidence.
- Release availability.
- Alternative explanations.
- Evidence quality.

Assign validation status independently from gap classification.

Supported outcomes:

- Candidate.
- Confirmed.
- Rejected.
- Inconclusive.

### 5.5.9 — Evaluate gap detection methodology

Status: Planned

Measure the usefulness and reliability of the implemented methodology.

Potential evaluation dimensions:

- Retrieval relevance.
- Evidence completeness.
- Version accuracy.
- Classification consistency.
- False-positive findings.
- False-negative findings.
- Human review requirements.
- Operational cost.
- Reproducibility.

Evaluate deterministic methods before determining whether embeddings,
hybrid retrieval, or language models provide meaningful improvements.

### 5.5.10 — Preserve documentation gap findings

Status: Planned

Produce a durable analytical report containing:

- Methodology.
- Evaluation dataset.
- Candidate findings.
- Confirmed findings.
- Rejected findings.
- Inconclusive findings.
- Supporting evidence.
- Reproducible analytical queries.
- Limitations.
- Recommended documentation improvements.

## Milestone 5.6 — Documentation opportunity prioritization

Status: Planned

Objective:

Transform validated documentation deficiencies into an actionable
prioritized improvement backlog.

Potential prioritization factors:

- Recurrence.
- Severity.
- Number of affected users represented in available evidence.
- Operational consequences.
- Version relevance.
- Evidence confidence.
- Documentation deficiency type.
- Estimated improvement effort.
- Availability of existing workarounds.

Do not present issue frequency as a direct measurement of total
software incident frequency or affected population.

Scoring should be transparent, reproducible, and explainable.

Any composite prioritization score must document its assumptions,
weighting, and limitations.

## Milestone 5.7 — Automated analytical reporting

Status: Planned

Objective:

Automate the production and refresh of repository intelligence reports.

Potential report categories:

- Repository health.
- Recurring problems.
- Emerging problems.
- Version-specific problems.
- Documentation coverage.
- Documentation gap candidates.
- Validated documentation gaps.
- Prioritized documentation opportunities.

Expected capabilities:

- Reproducible report generation.
- Scheduled or explicitly triggered refreshes.
- Historical comparison.
- Source evidence preservation.
- Data freshness indicators.
- Clear analytical limitations.

Reports should distinguish automatically generated observations
from findings that require human validation.

## Milestone 5.8 — Visualization and portfolio presentation

Status: Planned

Objective:

Present the platform as a coherent, technically credible portfolio
project through the existing Mintlify documentation site.

Potential content:

- Project overview.
- System architecture.
- Data acquisition workflow.
- Database design.
- Airflow orchestration.
- Repository health dashboards.
- Recurring problem analysis.
- Documentation retrieval demonstrations.
- Documentation gap findings.
- Prioritization examples.
- Validation evidence.
- Engineering tradeoffs.
- Known limitations.
- Future development opportunities.

Keep Repository Intelligence content separate from the Space Weather
project.

The portfolio should demonstrate engineering reasoning and analytical
capability rather than simply display generated charts or AI output.

## Cross-cutting engineering backlog

The following improvements should be addressed at appropriate milestone
boundaries.

| Improvement | Priority |
|---|---|
| Retained documentation acquisition regression tests | High |
| Retained transaction and recovery tests | High |
| Retrieval evaluation dataset | High |
| Reproducible environment setup documentation | High |
| Technical identifier search evaluation | High |
| Provider documentation acquisition | As required |
| Additional exact historical releases | As required |
| Periodic stable-release discovery | Medium |
| Periodic documentation revision checks | Medium |
| Semantic documentation change detection | Deferred |
| Vector embeddings and hybrid retrieval | Evaluation dependent |
| External language model integration | Evaluation dependent |
| Additional target repositories | Future expansion |

## Scope boundaries

The project is not currently intended to:

- Train a foundation model on GitHub repository data.
- Replace GitHub issue management.
- Automatically modify upstream repositories.
- Automatically submit documentation pull requests.
- Treat AI-generated conclusions as verified evidence.
- Acquire every historical Airflow release without demonstrated need.
- Introduce paid infrastructure without approval.
- Modify or replace the existing Space Weather Pipeline.

## Milestone completion standard

A milestone is complete when:

1. Its approved objective has been implemented.
2. Significant behavior has been validated.
3. Relevant database integrity has been independently verified.
4. Architectural decisions and tradeoffs are documented.
5. Analytical findings and reproducible queries are preserved.
6. Known limitations are recorded.
7. Unrelated project functionality is preserved.
8. Changes have been reviewed.
9. The repository owner has approved the implementation checkpoint.
10. Relevant project context files have been updated.

## Roadmap maintenance

Update this roadmap at meaningful milestone boundaries.

Preserve completed milestone history.

Do not silently expand the project scope.

Distinguish approved objectives from proposed implementation details.

Use `ARCHITECTURE.md` for system design and architectural decisions.

Use `HANDOFF.md` for current implementation state, operational details,
and immediate next steps.

Use `reports/` for detailed analytical findings and validation evidence.
