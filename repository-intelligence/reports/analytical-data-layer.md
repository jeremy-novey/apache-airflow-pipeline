# Analytical Data Layer

## Objective

Establish a reusable analytical foundation for identifying recurring user problems, documentation gaps, and developer experience improvement opportunities within Apache Airflow.

## Architecture

The analytical layer uses a dedicated PostgreSQL schema named `analytics`. Standard SQL views transform ingestion data into analysis-ready structures without duplicating stored records or modifying source tables.

## Analytical Views

| View | Purpose |
|---|---|
| `issue_labels` | Normalize JSONB labels into individual records. |
| `comment_summary` | Aggregate discussion activity and classify accounts. |
| `issue_conversation` | Measure conversation completeness. |
| `issue_lifecycle` | Calculate issue age, closure duration, and update recency. |
| `documentation_activity` | Identify explicitly labeled documentation issues and pull requests. |
| `issue_summary` | Consolidate issue attributes and analytical metrics. |

## Validation Results

Measured December 10, 2026.

| Metric | Result |
|---|---:|
| Analytical views | 6 |
| Source issues | 3,721 |
| Consolidated issues | 3,721 |
| Unique consolidated issues | 3,721 |
| Normalized issue labels | 11,294 |
| Label mismatches | 0 |
| Comment classification mismatches | 0 |
| Explicit documentation issues | 163 |
| Explicit documentation pull requests | 2,923 |
| Unlabeled issues | 226 |

All cardinality and aggregation integrity checks passed.

## Conversation Coverage

| Status | Issues |
|---|---:|
| Complete | 2,596 |
| Partial | 916 |
| Missing | 207 |
| Excess | 2 |

GitHub reported 17,587 expected issue comments, of which 10,693 were stored, representing approximately 60.8% aggregate coverage.

Conversation completeness is retained as an analytical confidence indicator to prevent incomplete discussions from being interpreted as low developer friction.

## Query Performance

A representative query identifying the 20 open issues with the highest human discussion volume produced the following results:

- Execution time: 131.554 ms
- Planning time: 1.250 ms
- Open issues evaluated: 885
- Parallel workers: 2
- Temporary sorting disk usage: approximately 29.5 MiB

Performance was acceptable for the current workload. Materialized views and additional indexes were deferred to avoid unnecessary architectural complexity.

## Design Decisions

- Separate analytical objects from ingestion tables.
- Use standard views to reflect current synchronized data.
- Normalize labels before performing aggregations.
- Use exact label matching for explicit documentation classifications.
- Use GitHub account classifications to distinguish bot and presumed human activity.
- Preserve issues without labels or comments.
- Calculate lifecycle metrics dynamically.
- Retain source URLs for evidence-based reporting.
- Consolidate analytical attributes into a single row per issue.

## Known Limitations

- Historical coverage is based on update timestamps rather than creation timestamps.
- Conversation histories may be incomplete.
- Matching comment counts do not guarantee complete conversation histories.
- GitHub accounts classified as `User` may perform automated activity.
- Issue closure duration does not necessarily represent resolution time.
- Explicit documentation labels do not identify implicit documentation gaps.
- Standard views recalculate aggregations during query execution.
- Performance measurements represent a single execution, not a controlled benchmark.
- Analytical counts change as incremental synchronization continues.

## Reproducibility

SQL definitions are maintained in:

- `airflow/include/repository_intelligence/sql/analytics_schema.sql`
- `airflow/include/repository_intelligence/sql/analytics_views.sql`

## Conclusion

The analytical layer provides a validated, reusable foundation for structured repository analysis without introducing additional infrastructure or AI dependencies. Subsequent milestones will use this foundation to discover and evaluate actionable documentation and developer experience improvements.