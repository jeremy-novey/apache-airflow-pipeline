
-- Repository Intelligence Pipeline
-- Milestone 5.4: Recurring Problem Detection
--
-- Purpose:
--   Reproduce recurring problem analysis and validate analytical integrity.
--
-- Prerequisites:
--   analytics_views.sql
--   exception_analytics.sql
--   version_analytics.sql
--   problem_analytics.sql
--
-- Scope:
--   apache/airflow (repository_id = 33884891)
--
-- Results reflect the current database state.
-- Historical baseline counts may change during incremental synchronization.

BEGIN TRANSACTION READ ONLY;

-- ============================================================
-- 1. Dataset and exception extraction coverage
-- ============================================================

-- 1.1 Source issue population

SELECT
    COUNT(*) AS total_issues,
    COUNT(*) FILTER (
        WHERE 'kind:bug' = ANY(label_names)
    ) AS bug_issues,
    COUNT(*) FILTER (
        WHERE body IS NULL OR BTRIM(body) = ''
    ) AS empty_descriptions
FROM analytics.issue_summary
WHERE repository_id = 33884891;


-- 1.2 Exception extraction metrics

SELECT
    COUNT(*) AS exception_occurrences,
    COUNT(DISTINCT issue_id) AS affected_issues,
    COUNT(DISTINCT raw_exception_type) AS distinct_exception_types,
    COUNT(*) FILTER (
        WHERE raw_exception_type IN ('Error', 'Exception')
    ) AS generic_occurrences
FROM analytics.issue_exceptions
WHERE repository_id = 33884891;


-- 1.3 Most frequently reported exception types

SELECT
    exception_type,
    COUNT(*) AS occurrences,
    COUNT(DISTINCT issue_id) AS affected_issues
FROM analytics.normalized_exceptions
WHERE repository_id = 33884891
GROUP BY exception_type
ORDER BY affected_issues DESC, exception_type
LIMIT 30;


-- 1.4 Exception detection coverage among bug reports

WITH extracted AS (
    SELECT DISTINCT repository_id, issue_id
    FROM analytics.issue_exceptions
    WHERE repository_id = 33884891
)
SELECT
    COUNT(*) AS bug_issues,
    COUNT(e.issue_id) AS bugs_with_exceptions,
    COUNT(*) FILTER (
        WHERE e.issue_id IS NULL
    ) AS bugs_without_exceptions,
    ROUND(
        100.0 * COUNT(e.issue_id) / NULLIF(COUNT(*), 0),
        2
    ) AS exception_coverage_pct
FROM analytics.issue_summary s
LEFT JOIN extracted e
    USING (repository_id, issue_id)
WHERE s.repository_id = 33884891
    AND 'kind:bug' = ANY(s.label_names);


-- 1.5 Signature classification distribution

SELECT
    signature_method,
    COUNT(*) AS occurrences,
    COUNT(DISTINCT issue_id) AS affected_issues,
    COUNT(*) FILTER (
        WHERE is_generic
    ) AS generic_occurrences
FROM analytics.error_signatures
WHERE repository_id = 33884891
GROUP BY signature_method
ORDER BY signature_method;


-- 1.6 Canonical transaction rollback signatures

SELECT
    exception_type,
    canonical_signature,
    COUNT(*) AS occurrences,
    COUNT(DISTINCT issue_id) AS affected_issues,
    COUNT(DISTINCT normalized_message) AS message_variants,
    ARRAY_AGG(
        DISTINCT issue_number ORDER BY issue_number
    ) AS issue_numbers
FROM analytics.error_signatures
WHERE repository_id = 33884891
    AND exception_type = 'sqlalchemy.exc.PendingRollbackError'
    AND canonical_signature IS NOT NULL
GROUP BY exception_type, canonical_signature
ORDER BY affected_issues DESC;


-- ============================================================
-- 2. Recurring exception signatures
-- ============================================================

-- 2.1 Recurrence summary

SELECT
    COUNT(*) AS recurring_signatures,
    COUNT(*) FILTER (
        WHERE signature_method = 'exact'
    ) AS exact_signatures,
    COUNT(*) FILTER (
        WHERE signature_method = 'canonical'
    ) AS canonical_signatures,
    COUNT(*) FILTER (
        WHERE distinct_issues >= 3
    ) AS signatures_with_3_plus,
    COUNT(*) FILTER (
        WHERE distinct_issues >= 5
    ) AS signatures_with_5_plus,
    SUM(distinct_issues) AS issue_associations,
    MAX(distinct_issues) AS largest_group
FROM analytics.recurring_errors
WHERE repository_id = 33884891;


-- 2.2 Ranked recurring error signatures

SELECT
    exception_type,
    LEFT(error_signature, 150) AS error_signature,
    signature_method,
    occurrences,
    distinct_issues,
    message_variants,
    issue_numbers
FROM analytics.recurring_errors
WHERE repository_id = 33884891
ORDER BY distinct_issues DESC,
    occurrences DESC,
    exception_type,
    error_signature;


-- 2.3 Deduplicated recurring error coverage

SELECT
    COUNT(*) AS issue_associations,
    COUNT(DISTINCT issue_number) AS unique_affected_issues,
    COUNT(*) - COUNT(DISTINCT issue_number)
        AS overlapping_associations
FROM analytics.recurring_errors r
CROSS JOIN LATERAL
    UNNEST(r.issue_numbers) AS u(issue_number)
WHERE r.repository_id = 33884891;


-- 2.4 Recurring signatures with open issues

SELECT
    r.exception_type,
    LEFT(r.error_signature, 150) AS error_signature,
    r.distinct_issues,
    COUNT(*) FILTER (
        WHERE s.state = 'open'
    ) AS open_issues,
    ARRAY_AGG(s.issue_number ORDER BY s.issue_number)
        FILTER (WHERE s.state = 'open') AS open_issue_numbers
FROM analytics.recurring_errors r
CROSS JOIN LATERAL
    UNNEST(r.issue_numbers) AS u(issue_number)
JOIN analytics.issue_summary s
    ON s.repository_id = r.repository_id
    AND s.issue_number = u.issue_number
WHERE r.repository_id = 33884891
GROUP BY
    r.exception_type,
    r.error_signature,
    r.signature_method,
    r.distinct_issues
HAVING COUNT(*) FILTER (
    WHERE s.state = 'open'
) > 0
ORDER BY open_issues DESC, r.distinct_issues DESC;


-- ============================================================
-- 3. Component and version analysis
-- ============================================================

-- 3.1 Recurring error concentration by component
--
-- Labels overlap. Component counts are not additive.
-- The minimum population of 20 is an analytical threshold,
-- not a statistical significance test.

WITH affected AS (
    SELECT DISTINCT
        repository_id,
        UNNEST(issue_numbers) AS issue_number
    FROM analytics.recurring_errors
    WHERE repository_id = 33884891
)
SELECT
    l.label_name,
    COUNT(DISTINCT l.issue_id) AS total_issues,
    COUNT(DISTINCT l.issue_id) FILTER (
        WHERE a.issue_number IS NOT NULL
    ) AS affected_issues,
    ROUND(
        100.0 * COUNT(DISTINCT l.issue_id) FILTER (
            WHERE a.issue_number IS NOT NULL
        ) / NULLIF(COUNT(DISTINCT l.issue_id), 0),
        2
    ) AS affected_pct
FROM analytics.issue_labels l
LEFT JOIN affected a
    USING (repository_id, issue_number)
WHERE l.repository_id = 33884891
    AND l.label_category IN ('area', 'provider')
GROUP BY l.label_name
HAVING COUNT(DISTINCT l.issue_id) >= 20
ORDER BY affected_pct DESC, total_issues DESC;


-- 3.2 Version extraction coverage

SELECT
    COUNT(*) AS version_rows,
    COUNT(DISTINCT issue_id) AS unique_issues,
    COUNT(*) FILTER (
        WHERE version_class = 'missing'
    ) AS missing_versions,
    COUNT(*) FILTER (
        WHERE normalized_version IS NOT NULL
    ) AS normalized_versions,
    COUNT(*) FILTER (
        WHERE version_class <> 'missing'
            AND normalized_version IS NULL
    ) AS unresolved_versions
FROM analytics.issue_versions
WHERE repository_id = 33884891;


-- 3.3 Version classification distribution

SELECT
    version_class,
    COUNT(*) AS issue_count,
    COUNT(normalized_version) AS normalized_count,
    COUNT(major_version) AS major_version_count,
    COUNT(minor_version) AS minor_version_count
FROM analytics.issue_versions
WHERE repository_id = 33884891
GROUP BY version_class
ORDER BY issue_count DESC;


-- 3.4 Recurring error concentration by release family
--
-- Includes exact reported releases only.
-- These rates do not measure software reliability.

WITH affected AS (
    SELECT DISTINCT
        repository_id,
        UNNEST(issue_numbers) AS issue_number
    FROM analytics.recurring_errors
    WHERE repository_id = 33884891
)
SELECT
    v.major_version,
    v.minor_version,
    COUNT(*) AS total_issues,
    COUNT(a.issue_number) AS affected_issues,
    ROUND(
        100.0 * COUNT(a.issue_number) / NULLIF(COUNT(*), 0),
        2
    ) AS affected_pct
FROM analytics.issue_versions v
LEFT JOIN affected a
    USING (repository_id, issue_number)
WHERE v.repository_id = 33884891
    AND v.version_class = 'release'
GROUP BY v.major_version, v.minor_version
ORDER BY v.major_version, v.minor_version;


-- 3.5 Recurring signatures spanning release families

SELECT
    r.exception_type,
    LEFT(r.error_signature, 150) AS error_signature,
    r.distinct_issues,
    COUNT(DISTINCT (v.major_version, v.minor_version))
        AS release_family_count,
    ARRAY_AGG(
        DISTINCT CONCAT(v.major_version, '.', v.minor_version)
        ORDER BY CONCAT(v.major_version, '.', v.minor_version)
    ) AS release_families
FROM analytics.recurring_errors r
CROSS JOIN LATERAL
    UNNEST(r.issue_numbers) AS u(issue_number)
JOIN analytics.issue_versions v
    ON v.repository_id = r.repository_id
    AND v.issue_number = u.issue_number
WHERE r.repository_id = 33884891
    AND v.version_class = 'release'
GROUP BY
    r.exception_type,
    r.error_signature,
    r.signature_method,
    r.distinct_issues
HAVING COUNT(
    DISTINCT (v.major_version, v.minor_version)
) >= 2
ORDER BY release_family_count DESC, r.distinct_issues DESC;


-- ============================================================
-- 4. Symptom-based recurring problems
-- ============================================================

-- 4.1 Problem detection summary

SELECT
    COUNT(*) AS problem_groups,
    SUM(distinct_issues) AS issue_associations,
    COUNT(*) FILTER (
        WHERE open_issues > 0
    ) AS groups_with_open_issues,
    SUM(open_issues) AS open_issue_associations,
    MAX(distinct_issues) AS largest_group
FROM analytics.recurring_problems
WHERE repository_id = 33884891;


-- 4.2 Ranked symptom-based problem groups

SELECT
    problem_key,
    problem_name,
    detection_method,
    distinct_issues,
    open_issues,
    closed_issues,
    documentation_labeled_issues,
    distinct_reporters,
    first_reported_at,
    last_reported_at,
    reporting_span_days,
    expected_comments,
    stored_comments,
    complete_conversations,
    comment_coverage_pct,
    issue_numbers
FROM analytics.recurring_problems
WHERE repository_id = 33884891
ORDER BY distinct_issues DESC, problem_key;


-- 4.3 Deduplicated symptom-based coverage

SELECT
    COUNT(*) AS issue_associations,
    COUNT(DISTINCT issue_id) AS unique_affected_issues,
    COUNT(*) - COUNT(DISTINCT issue_id)
        AS overlapping_associations,
    COUNT(DISTINCT issue_id) FILTER (
        WHERE state = 'open'
    ) AS unique_open_issues
FROM analytics.issue_problem_matches
WHERE repository_id = 33884891;


-- ============================================================
-- 5. Combined detection coverage
-- ============================================================

-- 5.1 Incremental coverage from symptom-based detection

WITH errors AS (
    SELECT DISTINCT
        UNNEST(issue_numbers) AS issue_number
    FROM analytics.recurring_errors
    WHERE repository_id = 33884891
),
symptoms AS (
    SELECT DISTINCT issue_number
    FROM analytics.issue_problem_matches
    WHERE repository_id = 33884891
),
coverage AS (
    SELECT
        COUNT(*) FILTER (
            WHERE e.issue_number IS NOT NULL
                AND s.issue_number IS NULL
        ) AS error_only,
        COUNT(*) FILTER (
            WHERE e.issue_number IS NULL
                AND s.issue_number IS NOT NULL
        ) AS symptom_only,
        COUNT(*) FILTER (
            WHERE e.issue_number IS NOT NULL
                AND s.issue_number IS NOT NULL
        ) AS both_methods,
        COUNT(*) AS total_unique_issues
    FROM errors e
    FULL OUTER JOIN symptoms s USING (issue_number)
)
SELECT
    *,
    ROUND(
        100.0 * symptom_only
        / NULLIF(error_only + both_methods, 0),
        2
    ) AS incremental_coverage_pct
FROM coverage;


-- 5.2 Combined issue status distribution

WITH detected AS (
    SELECT UNNEST(issue_numbers) AS issue_number
    FROM analytics.recurring_errors
    WHERE repository_id = 33884891

    UNION

    SELECT issue_number
    FROM analytics.issue_problem_matches
    WHERE repository_id = 33884891
)
SELECT
    s.state,
    s.state_reason,
    COUNT(*) AS issue_count,
    ROUND(
        100.0 * COUNT(*) / SUM(COUNT(*)) OVER (),
        2
    ) AS percentage
FROM detected d
JOIN analytics.issue_summary s USING (issue_number)
WHERE s.repository_id = 33884891
GROUP BY s.state, s.state_reason
ORDER BY issue_count DESC;


-- 5.3 Explicit documentation labels among detected issues

WITH detected AS (
    SELECT UNNEST(issue_numbers) AS issue_number
    FROM analytics.recurring_errors
    WHERE repository_id = 33884891

    UNION

    SELECT issue_number
    FROM analytics.issue_problem_matches
    WHERE repository_id = 33884891
)
SELECT
    COUNT(*) AS detected_issues,
    COUNT(*) FILTER (
        WHERE s.is_documentation_related
    ) AS documentation_labeled,
    COUNT(*) FILTER (
        WHERE NOT s.is_documentation_related
    ) AS not_documentation_labeled
FROM detected d
JOIN analytics.issue_summary s USING (issue_number)
WHERE s.repository_id = 33884891;


-- ============================================================
-- 6. Representative investigations
-- ============================================================

-- 6.1 Fixed investigation cohort
--
-- These issue numbers preserve the manually reviewed sample.
-- They do not automatically expand as new issues are ingested.

WITH investigation_groups AS (
    SELECT
        problem_name,
        UNNEST(issue_numbers) AS issue_number
    FROM (
        VALUES
            (
                'Missing log hostname',
                ARRAY[
                    42136, 51301, 56388, 58417,
                    63242, 63945, 64263, 65366
                ]
            ),
            (
                'Transaction reconnect failures',
                ARRAY[
                    57470, 59349, 60250, 61518,
                    61761, 63178, 74614
                ]
            ),
            (
                'Serialization and downgrade failures',
                ARRAY[64613, 68317, 69980]
            ),
            (
                'Execution timeout enforcement',
                ARRAY[
                    55866, 57712, 61467, 62516,
                    64048, 67227, 69678, 71514,
                    74716, 74717, 75394, 77875,
                    77993
                ]
            ),
            (
                'DAG version inflation',
                ARRAY[65674, 68941, 73739]
            )
    ) AS groups(problem_name, issue_numbers)
)
SELECT
    g.problem_name,
    COUNT(*) AS investigated_issues,
    COUNT(*) FILTER (
        WHERE s.state = 'open'
    ) AS open_issues,
    COUNT(*) FILTER (
        WHERE s.is_documentation_related
    ) AS documentation_labeled,
    SUM(s.expected_comments) AS expected_comments,
    SUM(s.stored_comments) AS stored_comments,
    COUNT(*) FILTER (
        WHERE s.conversation_status = 'complete'
    ) AS complete_conversations,
    ROUND(
        100.0 * SUM(s.stored_comments)
        / NULLIF(SUM(s.expected_comments), 0),
        2
    ) AS comment_coverage_pct
FROM investigation_groups g
JOIN analytics.issue_summary s USING (issue_number)
WHERE s.repository_id = 33884891
GROUP BY g.problem_name
ORDER BY investigated_issues DESC;


-- 6.2 Combined investigation conversation coverage

SELECT
    COUNT(*) AS investigated_issues,
    SUM(expected_comments) AS expected_comments,
    SUM(stored_comments) AS stored_comments,
    COUNT(*) FILTER (
        WHERE conversation_status = 'complete'
    ) AS complete_conversations,
    ROUND(
        100.0 * SUM(stored_comments)
        / NULLIF(SUM(expected_comments), 0),
        2
    ) AS coverage_pct
FROM analytics.issue_summary
WHERE repository_id = 33884891
    AND issue_number IN (
        42136, 51301, 56388, 58417,
        63242, 63945, 64263, 65366,
        57470, 59349, 60250, 61518,
        61761, 63178, 74614,
        64613, 68317, 69980,
        55866, 57712, 61467, 62516,
        64048, 67227, 69678, 71514,
        74716, 74717, 75394, 77875,
        77993, 65674, 68941, 73739
    );


-- ============================================================
-- 7. Structural validation
-- ============================================================

-- 7.1 Analytical view inventory

SELECT table_name
FROM information_schema.views
WHERE table_schema = 'analytics'
ORDER BY table_name;


-- 7.2 Exception processing integrity
--
-- All four counts should match.

SELECT
    (
        SELECT COUNT(*)
        FROM analytics.issue_exceptions
        WHERE repository_id = 33884891
    ) AS extracted,
    (
        SELECT COUNT(*)
        FROM analytics.normalized_exceptions
        WHERE repository_id = 33884891
    ) AS normalized,
    (
        SELECT COUNT(*)
        FROM analytics.error_signatures
        WHERE repository_id = 33884891
    ) AS classified,
    (
        SELECT COUNT(DISTINCT (issue_id, occurrence_number))
        FROM analytics.error_signatures
        WHERE repository_id = 33884891
    ) AS unique_occurrences;


-- 7.3 Recurring signature eligibility
--
-- All discrepancy counts should equal zero.

SELECT
    COUNT(*) FILTER (
        WHERE exception_type IN ('Error', 'Exception')
    ) AS generic_signatures,
    COUNT(*) FILTER (
        WHERE signature_method NOT IN ('exact', 'canonical')
            OR error_signature IS NULL
            OR error_signature = ''
    ) AS invalid_signatures,
    COUNT(*) FILTER (
        WHERE distinct_issues < 2
    ) AS nonrecurring_signatures,
    COUNT(*) FILTER (
        WHERE distinct_issues <> CARDINALITY(issue_numbers)
    ) AS issue_count_mismatches
FROM analytics.recurring_errors
WHERE repository_id = 33884891;


-- 7.4 Version coverage against source data

SELECT
    COUNT(*) AS source_issues,
    COUNT(v.issue_id) AS matched_version_rows,
    COUNT(*) FILTER (
        WHERE v.issue_id IS NULL
    ) AS missing_version_rows
FROM issues i
LEFT JOIN analytics.issue_versions v
    ON i.repository_id = v.repository_id
    AND i.id = v.issue_id
WHERE i.repository_id = 33884891;


-- 7.5 Symptom-based detection integrity
--
-- All discrepancy counts should equal zero.

SELECT
    COUNT(*) - COUNT(DISTINCT (issue_id, problem_key))
        AS duplicate_associations,
    COUNT(*) FILTER (
        WHERE problem_key IS NULL
            OR problem_name IS NULL
            OR detection_method IS NULL
    ) AS incomplete_classifications,
    COUNT(*) FILTER (
        WHERE 'kind:meta' = ANY(label_names)
    ) AS excluded_meta_issues
FROM analytics.issue_problem_matches
WHERE repository_id = 33884891;


-- 7.6 Problem group aggregation integrity
--
-- All discrepancy counts should equal zero.

SELECT
    COUNT(*) FILTER (
        WHERE distinct_issues < 2
    ) AS nonrecurring_groups,
    COUNT(*) FILTER (
        WHERE distinct_issues <> CARDINALITY(issue_numbers)
    ) AS issue_count_mismatches,
    COUNT(*) FILTER (
        WHERE distinct_issues <> open_issues + closed_issues
    ) AS state_count_mismatches,
    COUNT(*) FILTER (
        WHERE complete_conversations > distinct_issues
    ) AS conversation_count_mismatches
FROM analytics.recurring_problems
WHERE repository_id = 33884891;


COMMIT;
