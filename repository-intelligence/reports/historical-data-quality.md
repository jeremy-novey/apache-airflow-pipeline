# Historical data quality report

**Project:** Repository Intelligence Pipeline

**Source:** `apache/airflow` on GitHub

**Assessment date:** December 10, 2026

**Status:** Historical backfill verified; incremental synchronization pending

## Executive summary

The historical ingestion pipeline collected 61,738 unique issue, pull request, and conversation comment records in PostgreSQL. Verification established strong structural integrity, complete parent matching for stored comments, and substantial text and label coverage. The dataset is suitable for exploratory analytics and development of retrieval features, subject to the coverage limitations below.

## 1. Scope and methodology

The backfill targets records updated on or after `2025-12-10T12:29:07Z`, rather than records created during the preceding year. Each resource was synchronized separately against the live GitHub API. The dataset is not an atomic repository snapshot or an exhaustive archive of historical activity. Pull request review comments and review events are outside the current ingestion scope.

Records are stored using parameterized PostgreSQL upserts, with original API payloads retained as JSONB. Pages are persisted directly to the database; Airflow XCom carries configuration and summary statistics rather than the full historical corpus. Verification results below reflect the measured local database after the corrected backfill.

## 2. Dataset size and ingestion performance

| Resource | Before backfill | Final unique records | Final successful backfill records processed | Duration |
|---|---:|---:|---:|---:|
| Issues | 267 | 3,719 | 3,719 | 231.94 s |
| Pull requests | 500 | 17,510 | 17,510 | 308.47 s |
| Comments | 500 | 40,509 | 40,511 | 307.39 s (recovery run) |
| Total | 1,267 | 61,738 | 61,740 | — |

Processed counts can exceed unique stored counts because of overlap and upserts. The final database contains 60,471 more resource records than the baseline, approximately 48.73 times the original count. Durations are individual successful resource runs, not total elapsed project time.

| Storage metric | Bytes |
|---|---:|
| Baseline database | 24,140,823 |
| Final database | 389,381,143 |
| Pull requests table | 206,274,560 |
| Comments table | 149,897,216 |
| Issues table | 24,649,728 |
| Repositories table | 114,688 |
| Sync checkpoints table | 32,768 |

Final database size is approximately 371.35 MiB. Database size includes overhead beyond the listed table measurements.

## 3. Pagination defect and recovery

The initial comment backfill stopped after 300 pages (30,000 processed records), despite the oldest retrieved comments being dated March 6, 2026. A direct ascending API query demonstrated that comments existed near the intended December 2025 cutoff. The descending request at page 300 returned a full page without a next link.

The comment extraction strategy was changed to ascending timestamp-based segments, proactively restarting pagination after 100 pages or a full terminal page, with a one-second overlap and stall detection. Idempotent upserts handle overlapping records. The comment checkpoint alone was reset and the comment synchronization rerun; successful issue and pull request results were preserved.

| Metric | Initial | Corrected |
|---|---:|---:|
| Unique stored comments | 30,001 | 40,509 |
| Earliest stored comment update (UTC) | 2026-03-06 18:01:08 | 2025-12-10 12:52:21 |

Recovery added 10,508 net comments. The corrected earliest timestamp matched the independent ascending API diagnostic. This verifies recovery of the observed coverage gap, not absolute completeness of a mutable API dataset.

## 4. Synchronization checkpoints

All three resource checkpoints reported success, completed backfill, and the intended coverage start. The successful watermarks matched their respective run start times.

| Resource | Watermark (UTC) |
|---|---|
| Issues | 2026-12-10 12:29:28.443391 |
| Pull requests | 2026-12-10 12:33:21.206566 |
| Comments | 2026-12-10 13:40:47.652890 |

Using the run start rather than completion time supports subsequent overlapping incremental retrieval. Scheduled incremental synchronization has not yet been verified.

## 5. Temporal coverage

| Resource | Earliest stored update (UTC) | Latest stored update (UTC) |
|---|---|---|
| Issues | 2025-12-10 16:25:34 | 2026-12-10 12:15:08 |
| Pull requests | 2025-12-10 16:35:18 | 2026-12-10 12:32:54 |
| Comments | 2025-12-10 12:52:21 | 2026-12-10 13:41:49 |

All calendar months in the target interval contain records. The first and last months are partial. The following counts group records by their latest stored update, not by individual update events.

| Month | Issues | PRs | Comments | Total |
|---|---:|---:|---:|---:|
| 2025-12 | 95 | 496 | 1,827 | 2,418 |
| 2026-01 | 280 | 1,101 | 3,923 | 5,304 |
| 2026-02 | 266 | 869 | 3,636 | 4,771 |
| 2026-03 | 467 | 1,543 | 4,742 | 6,752 |
| 2026-04 | 245 | 1,551 | 3,615 | 5,411 |
| 2026-05 | 281 | 1,334 | 3,289 | 4,904 |
| 2026-06 | 276 | 1,186 | 2,912 | 4,374 |
| 2026-07 | 276 | 1,298 | 3,119 | 4,693 |
| 2026-08 | 200 | 1,040 | 2,381 | 3,621 |
| 2026-09 | 272 | 1,700 | 3,182 | 5,154 |
| 2026-10 | 394 | 2,005 | 3,376 | 5,775 |
| 2026-11 | 391 | 1,910 | 3,049 | 5,350 |
| 2026-12 | 276 | 1,477 | 1,458 | 3,211 |
| Total | 3,719 | 17,510 | 40,509 | 61,738 |

A total of 2,297 records were created before the cutoff: 1,288 issues, 987 PRs, and 22 comments. Creation-based metrics therefore describe a population selected by recent updates, not all records created in the repository during the period.

## 6. Structural integrity

| Check | Result |
|---|---|
| Duplicate resource IDs | 0 |
| Missing URLs or empty issue/PR titles | 0 |
| Empty comment bodies (tested predicate) | 0 |
| Raw payloads that are not JSON objects | 0 |
| Structured/raw ID mismatches | 0 |
| Structured/raw creation or update timestamp mismatches | 0 |
| PRs incorrectly stored as issues | 0 |
| Overlapping issue and PR numbers | 0 |
| Detected creation/update ordering anomalies | 1 |

PR #76202 has a creation timestamp of `2026-11-01 09:54:42Z` and an update timestamp of `2026-11-01 09:01:49Z`, a difference of 52 minutes 53 seconds in the unexpected direction. Both values match the original payload. The cause is unknown. Preserve the source record and exclude invalid intervals from applicable duration calculations rather than inventing corrected timestamps.

## 7. Resource relationships and conversation coverage

Comments link to issues or PRs by repository ID and shared issue number.

| Metric | Result |
|---|---:|
| Comments linked to issues | 10,681 |
| Comments linked to PRs | 29,828 |
| Unmatched comments | 0 |
| Issues with at least one stored comment | 3,015 / 3,719 (81.07%) |
| PRs with at least one stored comment | 11,028 / 17,510 (62.98%) |

Comparison of stored issue comments against the issue payload's reported comment count:

| Coverage status | Issues | Share |
|---|---:|---:|
| Matching count | 2,594 | 69.75% |
| Partial | 916 | 24.63% |
| Missing | 206 | 5.54% |
| Exceeds source count | 3 | 0.08% |

Matching counts include issues with zero expected and zero stored comments and do not establish comment identity. Partial conversations may reflect the historical window; excess counts may reflect asynchronous updates or deletions, but the cause has not been verified. Targeted conversation enrichment is preferred over indiscriminate historical expansion.

Two highly discussed issues (#59349 and #57470) mention `sqlalchemy.exc.PendingRollbackError` and have 83 stored comments combined. They are candidates for recurring-problem investigation, not confirmed common root causes or documentation gaps.

## 8. Issue and pull request states

| Issue state | Count | Share |
|---|---:|---:|
| Closed, completed | 2,487 | 66.87% |
| Open, no reason | 868 | 23.34% |
| Closed, not planned | 308 | 8.28% |
| Closed, duplicate | 40 | 1.08% |
| Open, reopened | 16 | 0.43% |

| PR state | Count | Share |
|---|---:|---:|
| Merged | 12,415 | 70.90% |
| Closed without merge | 4,014 | 22.92% |
| Open, non-draft | 896 | 5.12% |
| Open draft | 185 | 1.06% |

Among stored closed PRs, 75.57% were merged. There are 884 stored open issues and 1,081 stored open PRs including drafts.

| Open issue age | Count |
|---|---:|
| Under 30 days | 187 |
| 30–89 days | 145 |
| 90–179 days | 143 |
| 180–364 days | 148 |
| At least 365 days | 261 |

For 2,487 completed issues with valid creation-to-closure intervals, mean closure time is 170.23 days, median 29.07 days, and 90th percentile 465.67 days. The distribution is right-skewed. Closure does not necessarily mean a user's problem was resolved. Age and closure metrics describe the stored population, not the entire repository backlog.

## 9. Label taxonomy

All 21,229 issue and PR label fields contain JSON arrays.

| Resource | Labeled | Unlabeled | Coverage |
|---|---:|---:|---:|
| Issues | 3,492 | 227 | 93.90% |
| PRs | 16,446 | 1,064 | 93.92% |

| Top issue label | Occurrences | Top PR label | Occurrences |
|---|---:|---|---:|
| kind:bug | 1,906 | area:providers | 4,800 |
| area:core | 1,153 | area:dev-tools | 3,812 |
| kind:feature | 1,008 | kind:documentation | 2,817 |
| needs-triage | 948 | area:UI | 2,434 |
| area:providers | 651 | area:API | 2,090 |
| good first issue | 605 | area:task-sdk | 1,748 |
| area:UI | 549 | dependencies | 1,219 |
| kind:meta | 335 | ready for maintainer review | 1,121 |
| area:API | 253 | type:bug-fix | 893 |
| kind:documentation | 162 | javascript | 862 |

Documentation-related label occurrences: `kind:documentation` (162 issues, 2,817 PRs) and `type:doc-only` (5 issues, 211 PRs). Counts may overlap. An exploratory substring search also matched Docker labels; future documentation classification should use exact labels. Community labels are useful metadata, not definitive ground truth for documentation needs.

## 10. Text quality and volume

| Resource | With body | Without body | Average chars | Median chars | P95 chars | Maximum chars |
|---|---:|---:|---:|---:|---:|---:|
| Issues | 3,674 | 45 | 3,098 | 1,863 | 9,453 | 63,544 |
| PRs | 17,452 | 58 | 4,042 | 1,985 | 11,723 | 85,329 |
| Comments | 40,509 | 0 | 552 | 226 | 1,832 | 235,972 |

Body availability was measured using non-null and space-trimmed nonempty text; this does not establish semantic usefulness. Length statistics exclude NULL values but may include empty strings. All issues and PRs have titles.

| Resource | Characters (titles where applicable and bodies) |
|---|---:|
| Issues | 11,636,650 |
| PRs | 71,607,781 |
| Comments | 22,377,048 |
| Total | 105,621,479 |

At an illustrative four characters per token, the corpus represents approximately 26.4 million tokens before preprocessing. Actual model token counts may differ substantially, especially for code and logs. PRs account for approximately 67.8% of the measured text volume.

### Automated comments

Of 40,509 comments, 8,928 (22.04%) match the GitHub Bot user type or a `[bot]` login suffix. No comment has a NULL author.

| Account | Comments |
|---|---:|
| github-actions[bot] | 5,524 |
| boring-cyborg[bot] | 2,825 |
| dependabot[bot] | 575 |
| Other identified bots | 4 |

The remaining 31,581 comments are not identified as bots by this rule; they are not necessarily all human-authored.

## 11. Analytical readiness and design recommendations

| Capability | Assessment |
|---|---|
| Descriptive dashboards | Ready for stored-population metrics |
| Label-based filtering | Ready for exploratory use |
| Conversation retrieval | Ready with coverage qualifications |
| Recurring error discovery | Candidate analysis; validation required |
| Documentation gap detection | Candidate analysis; human review required |
| Semantic search | Preprocessing and retrieval evaluation pending |
| Scheduled incremental updates | Implementation and verification pending |

Preserve raw content, filter identifiable bot notifications by default for user-problem analysis, and retain them for operational analysis. Start with issues and associated comments, process PR text separately, and use token-aware chunking while preserving technical error messages and parent relationships. Evaluate embedding models and chunk sizes on representative examples before scaling. Incremental embedding generation should eventually avoid reprocessing unchanged text. These are proposed decisions, not implemented features.

## 12. Known limitations

- The dataset is selected by latest update time, not creation time or event history.
- Live pagination is mutable; observed temporal coverage does not prove exhaustive retrieval.
- Resource watermarks differ because synchronization runs separately.
- Old inactive issues and PRs may be absent; some conversations are incomplete.
- Deleted source records and historical edits are not reconstructed by the current pipeline.
- Inline PR review comments and review events are not collected.
- Existing labels can be incomplete, overlapping, or inconsistent.
- Bot identification is heuristic; text availability does not imply useful content.
- One source timestamp anomaly is retained and must be handled in relevant analytics.
- A successful historical checkpoint is not evidence of successful scheduled incremental operation.

## 13. Verification evidence and conclusion

Evidence consists of Airflow backfill logs, checkpoint queries, PostgreSQL counts, temporal distributions, structural checks, relationship queries, label queries, and content measurements collected during the historical verification milestone. Observed relationship and label queries completed in under 40 ms; content queries completed in under 451 ms in the local environment. These are observations, not controlled performance benchmarks.

The corrected historical dataset provides a defensible foundation for repository intelligence. The next engineering milestone is incremental extraction with checkpoint-based cutoffs, overlap, idempotent storage, and failure recovery. Re-run key integrity and coverage checks after synchronization changes and retain this report as the historical baseline.
