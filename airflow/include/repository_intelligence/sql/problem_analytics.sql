BEGIN;

CREATE OR REPLACE VIEW analytics.issue_problem_matches AS
WITH candidates AS (
    SELECT
        *,
        'kind:bug' = ANY(label_names) AS is_bug
    FROM analytics.issue_summary
    WHERE NOT ('kind:meta' = ANY(label_names))
)
SELECT
    i.repository_id,
    i.issue_id,
    i.issue_number,
    i.title,
    i.state,
    i.state_reason,
    i.author,
    i.created_at,
    i.updated_at,
    i.html_url,
    i.label_names,
    i.is_documentation_related,
    i.expected_comments,
    i.stored_comments,
    i.human_comments,
    i.conversation_status,
    p.problem_key,
    p.problem_name,
    p.detection_method
FROM candidates i
CROSS JOIN LATERAL (
    VALUES
        (
            'execution_timeout',
            'Execution timeout enforcement',
            'title_pattern',
            i.is_bug
                AND i.title ~* 'execution_timeout'
        ),
        (
            'deferrable_timeout',
            'Deferrable task timeout enforcement',
            'title_pattern',
            i.is_bug
                AND i.title ~* 'execution_timeout.*(deferr|defer)|(deferr|defer).*execution_timeout'
        ),
        (
            'partial_iam_permissions',
            'AWS resource leaks with partial IAM permissions',
            'title_pattern',
            i.is_bug
                AND i.title ILIKE '%partial iam permissions%'
        ),
        (
            'missing_log_hostname',
            'Missing log hostname',
            'symptom_pattern',
            (
                i.title ILIKE '%no host supplied%'
                OR i.body ILIKE '%no host supplied%'
                OR (
                    (
                        i.title ILIKE '%could not read served logs%'
                        OR i.body ILIKE '%could not read served logs%'
                    )
                    AND (
                        i.title ILIKE '%http://:8793%'
                        OR i.body ILIKE '%http://:8793%'
                    )
                )
            )
        ),
        (
            'dag_version_inflation',
            'DAG version inflation',
            'title_pattern',
            i.is_bug
                AND i.title ILIKE '%dag version inflation%'
        ),
        (
            'scheduler_event_race',
            'Scheduler event processing race condition',
            'title_pattern',
            i.is_bug
                AND i.title ILIKE '%race condition between scheduler processing%'
        )
) AS p (
    problem_key,
    problem_name,
    detection_method,
    is_match
)
WHERE p.is_match;


CREATE OR REPLACE VIEW analytics.recurring_problems AS
SELECT
    repository_id,
    problem_key,
    problem_name,
    detection_method,
    COUNT(*) AS distinct_issues,
    COUNT(*) FILTER (
        WHERE state = 'open'
    ) AS open_issues,
    COUNT(*) FILTER (
        WHERE state = 'closed'
    ) AS closed_issues,
    COUNT(*) FILTER (
        WHERE is_documentation_related
    ) AS documentation_labeled_issues,
    COUNT(DISTINCT author) AS distinct_reporters,
    MIN(created_at) AS first_reported_at,
    MAX(created_at) AS last_reported_at,
    ROUND(
        EXTRACT(EPOCH FROM (
            MAX(created_at) - MIN(created_at)
        )) / 86400,
        1
    ) AS reporting_span_days,
    SUM(expected_comments) AS expected_comments,
    SUM(stored_comments) AS stored_comments,
    SUM(human_comments) AS human_comments,
    COUNT(*) FILTER (
        WHERE conversation_status = 'complete'
    ) AS complete_conversations,
    ROUND(
        100.0 * SUM(stored_comments)
        / NULLIF(SUM(expected_comments), 0),
        2
    ) AS comment_coverage_pct,
    ARRAY_AGG(
        issue_number ORDER BY issue_number
    ) AS issue_numbers
FROM analytics.issue_problem_matches
GROUP BY
    repository_id,
    problem_key,
    problem_name,
    detection_method
HAVING COUNT(*) >= 2;

COMMIT;