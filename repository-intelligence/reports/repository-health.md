
# Repository Health and Activity Analysis

## Executive summary

This report establishes a quantitative baseline of the Apache Airflow
repository using data collected through the Repository Intelligence Pipeline.

The analysis examines development activity, issue backlog characteristics,
component-level discussion intensity, and documentation maintenance.

Several findings warrant further investigation:

- Monthly issue creation declined while pull request activity increased.
- Recorded issue closures exceeded new issue creation in 10 of 11
  complete calendar months.
- Nearly half of the observed open issue backlog is at least six months old.
- Documentation issues take longer to close than bug issues.
- Development environment issues exhibit relatively high discussion
  intensity and a longstanding backlog.
- Documentation-related pull requests represent an increasing proportion
  of merged development activity.
- Hundreds of issues without documentation labels contain explicit
  references to documentation.

These findings establish investigation priorities rather than confirmed
product deficiencies or documentation gaps.

## 1. Dataset and methodology

| Attribute | Value |
| --- | --- |
| Repository | apache/airflow |
| Analysis date | December 10, 2026 |
| Historical coverage start | December 10, 2025 |
| Complete calendar months analyzed | January–November 2026 |
| Observed issues | 3,721 |
| Observed open issues | 885 |
| Documentation-related issues | 163 |
| Analytical queries | 15 |
| Synchronization frequency | Hourly |

The pipeline collects GitHub issues, pull requests, and comments through
the GitHub REST API and stores them in PostgreSQL.

Analytical views provide normalized labels, conversation summaries,
lifecycle metrics, and documentation classifications.

Historical ingestion is based on resource update timestamps rather than
a complete repository snapshot. Consequently, older resources that have
not been updated within the coverage window may be absent.

The analysis was conducted using SQL without machine learning or
AI-based classification. This provides an interpretable baseline against
which more sophisticated analytical techniques can subsequently be
evaluated.

## 2. Repository activity

### Monthly activity

| Month | Issues created | Issues closed | PRs created | PRs merged |
| --- | ---: | ---: | ---: | ---: |
| January | 221 | 269 | 1,020 | 747 |
| February | 215 | 221 | 1,079 | 751 |
| March | 265 | 386 | 1,582 | 1,164 |
| April | 229 | 225 | 1,355 | 1,064 |
| May | 229 | 260 | 1,381 | 999 |
| June | 169 | 232 | 1,174 | 832 |
| July | 181 | 215 | 1,490 | 1,045 |
| August | 158 | 159 | 1,297 | 854 |
| September | 138 | 180 | 1,485 | 1,037 |
| October | 178 | 233 | 1,978 | 1,537 |
| November | 175 | 200 | 1,451 | 1,040 |
| Total | 2,158 | 2,580 | 15,292 | 11,070 |

Partial December months are excluded from calendar-month comparisons.

### Activity trends

| Monthly average | January–May | June–November | Change |
| --- | ---: | ---: | ---: |
| Issues created | 231.8 | 166.5 | -28.2% |
| PRs created | 1,283.4 | 1,479.2 | +15.3% |
| PRs merged | 945.0 | 1,057.5 | +11.9% |

Issue creation declined while development activity increased.

The repository recorded approximately 33 merged pull requests per
calendar day during the complete-month analysis period.

Recorded issue closures exceeded issue creation by 422. The ratio of
closures to creations was approximately 119.6%.

These measurements suggest substantial development activity and potential
backlog reduction. However, they do not establish exact historical
backlog changes because issue reopening events are not reconstructed.

Likewise, declining issue creation does not independently establish
improved software quality or reduced user friction.

## 3. Issue backlog health

### Open issue age distribution

| Age | Issues | Percentage |
| --- | ---: | ---: |
| Under 30 days | 188 | 21.2% |
| 30–89 days | 142 | 16.0% |
| 90–179 days | 145 | 16.4% |
| 180–364 days | 148 | 16.7% |
| 1–2 years | 149 | 16.8% |
| 2+ years | 113 | 12.8% |
| Total | 885 | 100% |

Approximately 46.3% of observed open issues are at least six months
old, and 29.6% are at least one year old.

Longstanding issues may represent opportunities for troubleshooting
guidance, documented workarounds, or clearer explanations of existing
behavior.

Issue age alone does not establish severity or documentation demand.

### Open issue inactivity

| Time since last update | Issues | Percentage |
| --- | ---: | ---: |
| Under 30 days | 347 | 39.2% |
| 30–89 days | 249 | 28.1% |
| 90–179 days | 133 | 15.0% |
| 180–364 days | 156 | 17.6% |

Approximately 67.3% of observed open issues have been updated within
the preceding 90 days.

The absence of issues with more than one year of inactivity reflects
the ingestion coverage window and should not be interpreted as evidence
that the repository contains no older inactive issues.

GitHub updates may also include automated activity rather than
substantive human engagement.

## 4. Issue closure duration

The following measurements include issues closed as completed with
valid lifecycle timestamps.

| Category | Sample | Mean days | Median days | P90 days |
| --- | ---: | ---: | ---: | ---: |
| Task | 24 | 546.2 | 146.5 | 1,842.4 |
| Feature | 621 | 289.3 | 73.5 | 923.0 |
| Documentation | 125 | 305.7 | 49.1 | 1,005.4 |
| Meta | 258 | 155.7 | 41.6 | 497.3 |
| Bug | 1,342 | 101.1 | 20.4 | 324.7 |

Documentation issues have a median closure duration approximately
2.4 times that of bug issues.

The difference between mean and median closure durations indicates
that longstanding issues substantially influence the average.

The 90th percentile for documentation issues exceeds 1,000 days,
indicating a pronounced long tail.

Further investigation is required to determine whether these
differences reflect prioritization, technical complexity, ownership,
resource constraints, or other factors.

Categories are not mutually exclusive. Issues may have multiple
kind labels.

## 5. Component-level activity

### Highest-volume functional areas

| Area | Total issues | Open issues | Open percentage |
| --- | ---: | ---: | ---: |
| Core | 1,153 | 233 | 20.2% |
| Providers | 653 | 84 | 12.9% |
| UI | 551 | 66 | 12.0% |
| API | 253 | 38 | 15.0% |
| Scheduler | 152 | 43 | 28.3% |
| Helm chart | 136 | 27 | 19.9% |
| Logging | 126 | 22 | 17.5% |
| Authentication | 100 | 8 | 8.0% |
| CLI | 80 | 13 | 16.3% |
| Dynamic task mapping | 68 | 15 | 22.1% |

Core, providers, and UI are natural starting points for investigating
recurring user problems because of their substantial issue volume.

Component size, adoption, complexity, and labeling practices are
potential confounding factors.

### Areas with high open percentages

The following comparison includes areas with at least 20 observed
issues.

| Area | Open issues | Open percentage |
| --- | ---: | ---: |
| DAG bundles | 12 | 50.0% |
| Data-aware scheduling | 17 | 45.9% |
| Task execution interface | 13 | 40.6% |
| Task SDK | 15 | 40.5% |
| Developer tools | 7 | 31.8% |
| Serialization | 12 | 30.0% |
| Coordinator | 6 | 30.0% |

High open percentages may reflect emerging functionality, unresolved
technical challenges, or differences in issue management practices.

### Areas with longstanding backlogs

The following comparison includes areas with at least five open issues.

| Area | Average open age (days) |
| --- | ---: |
| Webserver | 888.7 |
| Developer tools | 862.6 |
| Metadata database | 731.3 |
| Async operators | 664.4 |
| Development environment | 660.8 |
| Task execution interface | 599.9 |
| CI | 570.3 |

Development tools and development environments warrant investigation
from a developer experience perspective.

The minimum sample thresholds used in these comparisons are
exploratory safeguards rather than statistically validated cutoffs.

## 6. Discussion intensity

Discussion intensity provides an additional signal beyond issue volume.

Substantial discussion may indicate troubleshooting complexity,
unclear behavior, disagreement, collaboration, or implementation
difficulty.

### Initial analysis

| Area | Issues | Mean comments | Conversation completeness |
| --- | ---: | ---: | ---: |
| Performance | 47 | 4.64 | 83.0% |
| Development environment | 42 | 3.81 | 64.3% |
| Task SDK | 37 | 3.76 | 78.4% |
| Authentication | 100 | 3.67 | 81.0% |
| Airflow CTL | 30 | 3.57 | 90.0% |
| Webserver | 27 | 3.48 | 48.1% |
| Task execution interface | 32 | 3.47 | 50.0% |
| Metadata database | 47 | 3.40 | 61.7% |
| Providers | 653 | 3.17 | 67.5% |
| CLI | 80 | 3.06 | 77.5% |

Only areas with at least 20 observed issues are included.

Comments attributed to GitHub accounts classified as User are used
as a proxy for human discussion. This classification does not
independently verify that an account is operated by a human.

### Sensitivity analysis

Incomplete comment ingestion may distort component-level comparisons.

The analysis was repeated using only issues whose stored comment
counts match their expected GitHub comment counts.

| Area | Complete issues | Initial mean | Revised mean |
| --- | ---: | ---: | ---: |
| Development environment | 27 | 3.81 | 5.22 |
| Performance | 39 | 4.64 | 4.97 |
| Authentication | 81 | 3.67 | 4.05 |
| Task SDK | 29 | 3.76 | 3.97 |
| Providers | 441 | 3.17 | 3.75 |
| Metadata database | 29 | 3.40 | 3.28 |
| Airflow CTL | 27 | 3.57 | 3.26 |
| CLI | 62 | 3.06 | 3.23 |
| API | 183 | 2.94 | 3.22 |
| Core | 724 | 2.77 | 3.11 |

Development environment issues rank first in the restricted analysis.

Performance, authentication, Task SDK, and providers also remain
relatively discussion-intensive.

Development environment is a promising candidate for focused
developer experience investigation because it combines:

- High discussion intensity under both analytical approaches.
- An observed open issue percentage of 28.6%.
- An average open issue age of approximately 661 days.
- Relatively few explicitly labeled documentation issues.

These signals do not establish that documentation is responsible
for the observed discussion intensity.

Restricting the analysis to complete conversations may introduce
selection bias. Matching comment counts also do not guarantee that
all original comments are present.

## 7. Documentation demand

Documentation-related resources are identified using the explicit
GitHub labels kind:documentation and type:doc-only.

### Explicit documentation demand by component

| Area | Total issues | Documentation issues | Open documentation issues |
| --- | ---: | ---: | ---: |
| Providers | 653 | 17 | 0 |
| Core | 1,153 | 17 | 2 |
| API | 253 | 8 | 2 |
| Helm chart | 136 | 7 | 2 |
| Logging | 126 | 6 | 1 |
| Authentication | 100 | 5 | 0 |
| UI | 551 | 4 | 1 |
| Java SDK | 32 | 4 | 1 |
| Development environment | 42 | 3 | 1 |

Explicit documentation labels provide a baseline of recognized
documentation demand.

However, labels alone are unlikely to capture every issue that
could benefit from documentation improvements.

UI, providers, performance, and development environment issues
warrant further investigation because their overall activity or
discussion intensity contrasts with their explicit documentation
issue counts.

These discrepancies are investigation signals, not confirmed gaps.

## 8. Documentation maintenance activity

### Monthly documentation-related merges

| Month | Total merges | Documentation-related | Doc-only | Documentation share |
| --- | ---: | ---: | ---: | ---: |
| January | 747 | 100 | 18 | 13.4% |
| February | 751 | 125 | 15 | 16.6% |
| March | 1,164 | 141 | 5 | 12.1% |
| April | 1,064 | 113 | 10 | 10.6% |
| May | 999 | 177 | 18 | 17.7% |
| June | 832 | 152 | 3 | 18.3% |
| July | 1,045 | 189 | 35 | 18.1% |
| August | 854 | 149 | 15 | 17.4% |
| September | 1,037 | 240 | 27 | 23.1% |
| October | 1,537 | 327 | 3 | 21.3% |
| November | 1,040 | 213 | 15 | 20.5% |
| Total | 11,070 | 1,926 | 164 | 17.4% |

### Documentation activity trends

| Metric | January–May | June–November |
| --- | ---: | ---: |
| Documentation-related merges | 656 | 1,270 |
| Monthly average | 131.2 | 211.7 |
| Share of total merges | 13.9% | 20.0% |

Average monthly documentation-related merges increased by
approximately 61.3%.

Documentation-related activity grew faster than overall merge activity.

This may indicate increased documentation investment, changing
labeling practices, or a combination of both.

The analysis does not inspect individual changed files. Unlabeled
documentation changes are therefore not captured, and labeled
pull requests are not independently verified to contain
documentation changes.

## 9. Documentation backlog

| Metric | Value |
| --- | ---: |
| Total documentation issues | 163 |
| Open | 28 |
| Closed as completed | 125 |
| Closed as not planned | 10 |
| Open percentage | 17.2% |
| Open for at least one year | 11 |
| Mean open age | 512.9 days |
| Median open age | 310.5 days |

Documentation issues have a lower observed open percentage than
the overall issue population.

However, 39.3% of open documentation issues are at least one year
old, compared with 29.6% of all observed open issues.

This suggests that some documentation work may be particularly
difficult to complete.

### Recognized documentation needs

Selected open documentation issues illustrate several themes.

| Issue | Subject |
| --- | --- |
| [#10260](https://github.com/apache/airflow/issues/10260) | Configuration reference discoverability |
| [#25061](https://github.com/apache/airflow/issues/25061) | XCom behavior in task mapping |
| [#33167](https://github.com/apache/airflow/issues/33167) | Custom decorator documentation |
| [#40851](https://github.com/apache/airflow/issues/40851) | Persona-based quick start guides |
| [#50634](https://github.com/apache/airflow/issues/50634) | Task SDK versioning |
| [#61344](https://github.com/apache/airflow/issues/61344) | DAG versioning |
| [#62405](https://github.com/apache/airflow/issues/62405) | Docker errors in GitHub Codespaces |
| [#71945](https://github.com/apache/airflow/issues/71945) | Operators documentation |
| [#71948](https://github.com/apache/airflow/issues/71948) | Real-world DAG debugging |
| [#74376](https://github.com/apache/airflow/issues/74376) | Machine-readable documentation for coding agents |
| [#77834](https://github.com/apache/airflow/issues/77834) | AI and Hugging Face examples |
| [#77835](https://github.com/apache/airflow/issues/77835) | End-to-end model development example |

The preliminary themes include:

- Troubleshooting and debugging.
- Configuration and deployment.
- Learning and onboarding.
- Technical concepts and behavior.
- Documentation infrastructure.
- AI integration and examples.

These classifications are based on issue titles and require
validation against issue descriptions and conversations.

Recognized documentation needs will be used as reference cases
during subsequent documentation gap analysis.

## 10. Potential hidden documentation gaps

A preliminary keyword search was conducted against issues without
explicit documentation labels.

The search included the following terms:

- documentation
- docs
- documented
- undocumented

| Metric | Count |
| --- | ---: |
| Non-documentation-labeled issues | 3,558 |
| Title matches | 26 |
| Description matches | 586 |
| Unique matching issues | 589 |
| Open matching issues | 182 |

Approximately 16.6% of non-documentation-labeled issues contain
explicit references to documentation.

There are approximately 6.5 times as many open, non-documentation-
labeled issues mentioning documentation as explicitly labeled
open documentation issues.

This provides a candidate pool for subsequent investigation.

Keyword matching cannot distinguish between:

- Missing documentation.
- Incorrect documentation.
- Confusing explanations.
- References to existing documentation.
- Incidental mentions.
- Issue template content.
- Product defects unrelated to documentation.

The 589 matching issues must not be interpreted as 589
documentation gaps.

More sophisticated classification and evidence review will be
introduced in subsequent milestones.

## 11. Investigation priorities

The following priorities are derived from the observed analytical
signals. They are provisional and do not constitute a formal
opportunity ranking.

| Investigation area | Supporting signals | Proposed investigation |
| --- | --- | --- |
| Development environment | High discussion intensity and longstanding backlog | Identify recurring setup and contributor onboarding difficulties |
| Performance | High discussion intensity | Identify recurring performance troubleshooting questions |
| Providers | High issue and discussion volume | Identify recurring integration and configuration problems |
| Core | Largest observed issue volume | Extract recurring errors and behavioral misunderstandings |
| UI | High issue volume and low explicit documentation share | Investigate discoverability and workflow confusion |
| Task SDK | High discussion intensity and open percentage | Investigate runtime behavior and version compatibility |
| Authentication | High discussion intensity | Investigate configuration and integration difficulties |
| Metadata database | Longstanding backlog and substantial discussion | Investigate recurring database and migration problems |

The next analytical phase will examine issue content rather than
relying exclusively on aggregate metrics.

## 12. Methodological limitations

### Historical coverage

The dataset contains resources updated within the ingestion
coverage window. It is not a complete historical repository snapshot.

Older inactive issues may be absent, and observed backlog
characteristics may differ from those of the entire repository.

### Conversation completeness

Some historical issue conversations are only partially represented.

Comment-based measurements may underestimate discussion intensity.

Matching expected and stored comment counts provide a useful
completeness indicator but do not guarantee exact conversation
reconstruction.

### Label dependence

GitHub labels are applied through repository-specific practices.

Labels may be incomplete, inconsistent, or changed over time.
Issues can belong to multiple categories, and category totals
should not be interpreted as mutually exclusive populations.

### Activity interpretation

Issue volume does not independently establish product quality.

Discussion volume does not independently establish user confusion.

Issue closure does not necessarily indicate problem resolution.

Merged pull requests do not necessarily represent user-facing
product changes.

### Automation

Automated accounts may contribute to repository activity.

The analysis does not comprehensively separate automated pull
requests from human-authored development work.

### Temporal consistency

The ingestion pipeline continues to update the database hourly.

The exploratory queries were executed sequentially rather than
against a single frozen database snapshot. Small differences
between analytical results are therefore possible.

### Analytical thresholds

Minimum sample sizes and keyword filters are exploratory
heuristics.

No formal statistical significance or causal relationships
are established by this report.

## 13. Reproducibility

The analytical queries are maintained in:

    airflow/include/repository_intelligence/sql/repository_health.sql

Supporting analytical views are maintained in:

    airflow/include/repository_intelligence/sql/analytics_views.sql

All 15 repository health queries were successfully executed
against the PostgreSQL application database.

The current implementation assumes that Apache Airflow is the
only repository stored in the database. Additional repository
filtering or grouping will be required before extending the
analysis to multiple repositories.

Because ingestion is ongoing, subsequent executions will
produce updated measurements rather than necessarily reproducing
the exact values recorded in this report.

## 14. Conclusion

The Repository Intelligence Pipeline provides an interpretable
foundation for evaluating repository activity, issue backlog
characteristics, developer friction, and documentation demand.

The analysis identifies several areas where deeper investigation
may uncover opportunities to improve developer experience,
troubleshooting guidance, and documentation effectiveness.

Development environment issues are a particularly promising
candidate for focused investigation, while core, providers,
and UI provide substantial populations for recurring problem
analysis.

The next phase will move beyond aggregate repository statistics
to identify recurring technical problems, extract supporting
evidence, and evaluate whether documentation improvements could
reduce user and developer friction.

The objective is not simply to produce repository statistics,
but to convert repository activity into evidence-supported
recommendations.
