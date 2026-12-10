
-- Repository Intelligence Pipeline
-- Milestone 5.3: Repository Health and Activity Baselines
-- Target repository: apache/airflow
--
-- Methodological limitations:
-- Historical coverage is based on resource update timestamps.
-- The dataset is not a complete historical repository snapshot.
-- Comment ingestion may be incomplete.
-- Human comments represent GitHub accounts classified as User.
-- Documentation classification is based on explicit labels.
-- First and last calendar months may represent partial months.
-- Issue closure does not necessarily indicate problem resolution.
-- Issues may belong to multiple label categories.
--
-- All queries are read-only.


-- ============================================================
-- 1. Monthly issue creation
-- ============================================================

SELECT
    TO_CHAR(DATE_TRUNC('month', s.created_at AT TIME ZONE 'UTC'), 'YYYY-MM') AS month,
    COUNT(*) AS issues_created
FROM analytics.issue_summary s
JOIN public.sync_checkpoints c
    ON s.repository_id = c.repository_id
    AND c.resource_type = 'issues'
WHERE s.created_at >= c.coverage_start
GROUP BY 1
ORDER BY 1;


-- ============================================================
-- 2. Monthly issue closure
-- ============================================================

SELECT
    TO_CHAR(DATE_TRUNC('month', s.closed_at AT TIME ZONE 'UTC'), 'YYYY-MM') AS month,
    COUNT(*) AS issues_closed,
    COUNT(*) FILTER (WHERE s.state_reason = 'completed') AS completed,
    COUNT(*) FILTER (WHERE s.state_reason = 'not_planned') AS not_planned,
    COUNT(*) FILTER (WHERE s.state_reason = 'duplicate') AS duplicates
FROM analytics.issue_summary s
JOIN public.sync_checkpoints c
    ON s.repository_id = c.repository_id
    AND c.resource_type = 'issues'
WHERE s.state = 'closed'
    AND s.closed_at >= c.coverage_start
GROUP BY 1
ORDER BY 1;


-- ============================================================
-- 3. Monthly pull request creation
-- ============================================================

SELECT
    TO_CHAR(DATE_TRUNC('month', p.created_at AT TIME ZONE 'UTC'), 'YYYY-MM') AS month,
    COUNT(*) AS prs_created
FROM public.pull_requests p
JOIN public.sync_checkpoints c
    ON p.repository_id = c.repository_id
    AND c.resource_type = 'pull_requests'
WHERE p.created_at >= c.coverage_start
GROUP BY 1
ORDER BY 1;


-- ============================================================
-- 4. Monthly pull request merges
-- ============================================================

SELECT
    TO_CHAR(DATE_TRUNC('month', p.merged_at AT TIME ZONE 'UTC'), 'YYYY-MM') AS month,
    COUNT(*) AS prs_merged
FROM public.pull_requests p
JOIN public.sync_checkpoints c
    ON p.repository_id = c.repository_id
    AND c.resource_type = 'pull_requests'
WHERE p.merged_at >= c.coverage_start
GROUP BY 1
ORDER BY 1;


-- ============================================================
-- 5. Open issue age distribution
-- ============================================================

SELECT
    CASE
        WHEN open_age_days < 30 THEN '1. Under 30 days'
        WHEN open_age_days < 90 THEN '2. 30-89 days'
        WHEN open_age_days < 180 THEN '3. 90-179 days'
        WHEN open_age_days < 365 THEN '4. 180-364 days'
        WHEN open_age_days < 730 THEN '5. 1-2 years'
        WHEN open_age_days >= 730 THEN '6. 2+ years'
        ELSE '7. Unknown'
    END AS age_group,
    COUNT(*) AS open_issues
FROM analytics.issue_summary
WHERE state = 'open'
GROUP BY 1
ORDER BY 1;


-- ============================================================
-- 6. Open issue inactivity
-- ============================================================

SELECT
    CASE
        WHEN days_since_update < 30 THEN '1. Under 30 days'
        WHEN days_since_update < 90 THEN '2. 30-89 days'
        WHEN days_since_update < 180 THEN '3. 90-179 days'
        WHEN days_since_update < 365 THEN '4. 180-364 days'
        WHEN days_since_update >= 365 THEN '5. 1+ years'
        ELSE '6. Unknown'
    END AS inactivity_group,
    COUNT(*) AS open_issues
FROM analytics.issue_summary
WHERE state = 'open'
GROUP BY 1
ORDER BY 1;


-- ============================================================
-- 7. Issue closure duration by category
-- Minimum sample: 10 completed issues.
-- ============================================================

SELECT
    l.label_name,
    COUNT(*) AS completed_issues,
    ROUND(AVG(s.closure_duration_days)::numeric, 1) AS avg_days,
    ROUND(
        PERCENTILE_CONT(0.5) WITHIN GROUP (
            ORDER BY s.closure_duration_days
        )::numeric, 1
    ) AS median_days,
    ROUND(
        PERCENTILE_CONT(0.9) WITHIN GROUP (
            ORDER BY s.closure_duration_days
        )::numeric, 1
    ) AS p90_days
FROM analytics.issue_summary s
JOIN analytics.issue_labels l
    ON s.repository_id = l.repository_id
    AND s.issue_id = l.issue_id
WHERE s.state = 'closed'
    AND s.state_reason = 'completed'
    AND s.closure_duration_days IS NOT NULL
    AND l.label_category = 'kind'
GROUP BY l.label_name
HAVING COUNT(*) >= 10
ORDER BY median_days DESC;


-- ============================================================
-- 8. Component-level issue activity
-- ============================================================

SELECT
    l.label_name,
    COUNT(*) AS total_issues,
    COUNT(*) FILTER (WHERE s.state = 'open') AS open_issues,
    COUNT(*) FILTER (WHERE s.state = 'closed') AS closed_issues,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE s.state = 'open')
        / COUNT(*), 1
    ) AS open_pct,
    ROUND(
        AVG(s.open_age_days) FILTER (
            WHERE s.state = 'open'
        )::numeric, 1
    ) AS avg_open_age_days
FROM analytics.issue_summary s
JOIN analytics.issue_labels l
    ON s.repository_id = l.repository_id
    AND s.issue_id = l.issue_id
WHERE l.label_category = 'area'
GROUP BY l.label_name
ORDER BY total_issues DESC;


-- ============================================================
-- 9. Component-level discussion intensity
-- Minimum sample: 20 issues.
-- ============================================================

SELECT
    l.label_name,
    COUNT(*) AS total_issues,
    SUM(s.human_comments) AS human_comments,
    ROUND(AVG(s.human_comments)::numeric, 2) AS avg_human_comments,
    ROUND(AVG(s.unique_human_authors)::numeric, 2) AS avg_participants,
    COUNT(*) FILTER (
        WHERE s.human_comments >= 10
    ) AS highly_discussed_issues,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE s.conversation_status = 'complete'
        ) / COUNT(*), 1
    ) AS complete_conversation_pct
FROM analytics.issue_summary s
JOIN analytics.issue_labels l
    ON s.repository_id = l.repository_id
    AND s.issue_id = l.issue_id
WHERE l.label_category = 'area'
GROUP BY l.label_name
HAVING COUNT(*) >= 20
ORDER BY avg_human_comments DESC;


-- ============================================================
-- 10. Discussion intensity sensitivity analysis
-- Minimum sample: 20 issues with matching comment counts.
-- Matching counts do not guarantee complete conversations.
-- ============================================================

SELECT
    l.label_name,
    COUNT(*) AS complete_issues,
    ROUND(AVG(s.human_comments)::numeric, 2) AS avg_human_comments,
    ROUND(AVG(s.unique_human_authors)::numeric, 2) AS avg_participants,
    COUNT(*) FILTER (
        WHERE s.human_comments >= 10
    ) AS highly_discussed_issues
FROM analytics.issue_summary s
JOIN analytics.issue_labels l
    ON s.repository_id = l.repository_id
    AND s.issue_id = l.issue_id
WHERE l.label_category = 'area'
    AND s.conversation_status = 'complete'
GROUP BY l.label_name
HAVING COUNT(*) >= 20
ORDER BY avg_human_comments DESC;


-- ============================================================
-- 11. Explicit documentation demand by component
-- ============================================================

SELECT
    l.label_name,
    COUNT(*) AS total_issues,
    COUNT(*) FILTER (
        WHERE s.is_documentation_related
    ) AS documentation_issues,
    COUNT(*) FILTER (
        WHERE s.is_documentation_related
        AND s.state = 'open'
    ) AS open_documentation_issues,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE s.is_documentation_related
        ) / COUNT(*), 1
    ) AS documentation_pct
FROM analytics.issue_summary s
JOIN analytics.issue_labels l
    ON s.repository_id = l.repository_id
    AND s.issue_id = l.issue_id
WHERE l.label_category = 'area'
GROUP BY l.label_name
HAVING COUNT(*) FILTER (
    WHERE s.is_documentation_related
) > 0
ORDER BY documentation_issues DESC;


-- ============================================================
-- 12. Monthly documentation maintenance activity
-- ============================================================

SELECT
    TO_CHAR(DATE_TRUNC('month', p.merged_at AT TIME ZONE 'UTC'), 'YYYY-MM') AS month,
    COUNT(*) AS total_merged_prs,
    COUNT(*) FILTER (
        WHERE d.resource_id IS NOT NULL
    ) AS documentation_prs,
    COUNT(*) FILTER (
        WHERE d.is_doc_only
    ) AS doc_only_prs,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE d.resource_id IS NOT NULL
        ) / COUNT(*), 1
    ) AS documentation_pct
FROM public.pull_requests p
JOIN public.sync_checkpoints c
    ON p.repository_id = c.repository_id
    AND c.resource_type = 'pull_requests'
LEFT JOIN analytics.documentation_activity d
    ON d.repository_id = p.repository_id
    AND d.resource_id = p.id
    AND d.resource_type = 'pull_request'
WHERE p.merged_at >= c.coverage_start
GROUP BY 1
ORDER BY 1;


-- ============================================================
-- 13. Documentation issue backlog
-- ============================================================

SELECT
    COUNT(*) AS total_documentation_issues,
    COUNT(*) FILTER (
        WHERE state = 'open'
    ) AS open_issues,
    COUNT(*) FILTER (
        WHERE state = 'closed'
        AND state_reason = 'completed'
    ) AS completed_issues,
    COUNT(*) FILTER (
        WHERE state = 'closed'
        AND state_reason = 'not_planned'
    ) AS not_planned,
    COUNT(*) FILTER (
        WHERE state = 'closed'
        AND state_reason = 'duplicate'
    ) AS duplicates,
    COUNT(*) FILTER (
        WHERE state = 'open'
        AND open_age_days >= 365
    ) AS open_over_one_year,
    ROUND(AVG(open_age_days)::numeric, 1) AS avg_open_age_days,
    ROUND(
        PERCENTILE_CONT(0.5) WITHIN GROUP (
            ORDER BY open_age_days
        )::numeric, 1
    ) AS median_open_age_days
FROM analytics.issue_summary
WHERE is_documentation_related;


-- ============================================================
-- 14. Outstanding documentation issues
-- ============================================================

SELECT
    issue_number,
    title,
    ROUND(open_age_days::numeric) AS age_days,
    ROUND(days_since_update::numeric) AS inactive_days,
    human_comments,
    conversation_status,
    area_labels
FROM analytics.issue_summary
WHERE is_documentation_related
    AND state = 'open'
ORDER BY open_age_days DESC;


-- ============================================================
-- 15. Unlabeled documentation opportunity baseline
-- Keyword matches are candidates, not confirmed gaps.
-- ============================================================

SELECT
    COUNT(*) AS non_documentation_issues,
    COUNT(*) FILTER (
        WHERE title ~* '\m(documentation|docs|documented|undocumented)\M'
    ) AS title_matches,
    COUNT(*) FILTER (
        WHERE body ~* '\m(documentation|docs|documented|undocumented)\M'
    ) AS body_matches,
    COUNT(*) FILTER (
        WHERE title ~* '\m(documentation|docs|documented|undocumented)\M'
        OR body ~* '\m(documentation|docs|documented|undocumented)\M'
    ) AS combined_matches,
    COUNT(*) FILTER (
        WHERE state = 'open'
        AND (
            title ~* '\m(documentation|docs|documented|undocumented)\M'
            OR body ~* '\m(documentation|docs|documented|undocumented)\M'
        )
    ) AS open_matches
FROM analytics.issue_summary
WHERE NOT is_documentation_related;
