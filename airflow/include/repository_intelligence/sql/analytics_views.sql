-- Normalize issue labels into individual rows.
CREATE OR REPLACE VIEW analytics.issue_labels AS
SELECT
    i.repository_id,
    i.id AS issue_id,
    i.number AS issue_number,
    label->>'name' AS label_name,
    label->>'description' AS label_description,
    CASE
        WHEN strpos(label->>'name', ':') > 0
        THEN split_part(label->>'name', ':', 1)
        ELSE NULL
    END AS label_category
FROM public.issues AS i
CROSS JOIN LATERAL jsonb_array_elements(i.labels) AS label;

-- Aggregate discussion activity by repository and issue or PR number.
CREATE OR REPLACE VIEW analytics.comment_summary AS
SELECT
    repository_id,
    issue_number,
    COUNT(*) AS total_comments,
    COUNT(*) FILTER (
        WHERE raw_data->'user'->>'type' = 'User'
    ) AS human_comments,
    COUNT(*) FILTER (
        WHERE raw_data->'user'->>'type' = 'Bot'
    ) AS bot_comments,
    COUNT(*) FILTER (
        WHERE (raw_data->'user'->>'type')
            IS DISTINCT FROM 'User'
        AND (raw_data->'user'->>'type')
            IS DISTINCT FROM 'Bot'
    ) AS unknown_comments,
    COUNT(DISTINCT author) FILTER (
        WHERE raw_data->'user'->>'type' = 'User'
    ) AS unique_human_authors,
    MIN(created_at) AS first_comment_at,
    MAX(created_at) AS last_comment_at,
    MAX(updated_at) AS latest_comment_update
FROM public.comments
GROUP BY repository_id, issue_number;

-- Compare stored issue comments with GitHub-reported counts.
CREATE OR REPLACE VIEW analytics.issue_conversation AS
SELECT
    i.repository_id,
    i.id AS issue_id,
    i.number AS issue_number,
    i.comments_count AS expected_comments,
    COALESCE(c.total_comments, 0) AS stored_comments,
    COALESCE(c.human_comments, 0) AS human_comments,
    COALESCE(c.bot_comments, 0) AS bot_comments,
    COALESCE(c.unknown_comments, 0) AS unknown_comments,
    COALESCE(c.unique_human_authors, 0) AS unique_human_authors,
    c.first_comment_at,
    c.last_comment_at,
    c.latest_comment_update,
    CASE
        WHEN i.comments_count IS NULL THEN 'unknown'
        WHEN COALESCE(c.total_comments, 0) = i.comments_count
            THEN 'complete'
        WHEN COALESCE(c.total_comments, 0) = 0
            THEN 'missing'
        WHEN c.total_comments < i.comments_count
            THEN 'partial'
        ELSE 'excess'
    END AS conversation_status
FROM public.issues AS i
LEFT JOIN analytics.comment_summary AS c
    ON i.repository_id = c.repository_id
    AND i.number = c.issue_number;

-- Calculate issue age and closure duration.
CREATE OR REPLACE VIEW analytics.issue_lifecycle AS
SELECT
    repository_id,
    id AS issue_id,
    number AS issue_number,
    state,
    state_reason,
    created_at,
    updated_at,
    closed_at,
    CASE
        WHEN state = 'open'
            AND created_at <= CURRENT_TIMESTAMP
        THEN EXTRACT(EPOCH FROM (
            CURRENT_TIMESTAMP - created_at
        )) / 86400.0
    END AS open_age_days,
    CASE
        WHEN state = 'closed'
            AND closed_at >= created_at
        THEN EXTRACT(EPOCH FROM (
            closed_at - created_at
        )) / 86400.0
    END AS closure_duration_days,
    CASE
        WHEN updated_at >= created_at
            AND updated_at <= CURRENT_TIMESTAMP
        THEN EXTRACT(EPOCH FROM (
            CURRENT_TIMESTAMP - updated_at
        )) / 86400.0
    END AS days_since_update
FROM public.issues;

-- Identify explicitly labeled documentation activity.
CREATE OR REPLACE VIEW analytics.documentation_activity AS
WITH resources AS (
    SELECT
        'issue'::text AS resource_type,
        repository_id,
        id AS resource_id,
        number,
        title,
        state,
        labels,
        created_at,
        updated_at,
        closed_at,
        NULL::timestamptz AS merged_at,
        html_url
    FROM public.issues

    UNION ALL

    SELECT
        'pull_request'::text AS resource_type,
        repository_id,
        id AS resource_id,
        number,
        title,
        state,
        labels,
        created_at,
        updated_at,
        closed_at,
        merged_at,
        html_url
    FROM public.pull_requests
)
SELECT
    resource_type,
    repository_id,
    resource_id,
    number,
    title,
    state,
    labels @> '[{"name": "kind:documentation"}]'::jsonb
        AS is_documentation,
    labels @> '[{"name": "type:doc-only"}]'::jsonb
        AS is_doc_only,
    created_at,
    updated_at,
    closed_at,
    merged_at,
    html_url
FROM resources
WHERE
    labels @> '[{"name": "kind:documentation"}]'::jsonb
    OR labels @> '[{"name": "type:doc-only"}]'::jsonb;

-- Consolidate issue attributes and analytical metrics.
CREATE OR REPLACE VIEW analytics.issue_summary AS
WITH label_summary AS (
    SELECT
        repository_id,
        issue_id,
        COUNT(*) AS label_count,
        ARRAY_AGG(label_name ORDER BY label_name)
            AS label_names,
        ARRAY_AGG(label_name ORDER BY label_name)
            FILTER (WHERE label_category = 'area')
            AS area_labels,
        ARRAY_AGG(label_name ORDER BY label_name)
            FILTER (WHERE label_category = 'provider')
            AS provider_labels,
        ARRAY_AGG(label_name ORDER BY label_name)
            FILTER (WHERE label_category = 'kind')
            AS kind_labels
    FROM analytics.issue_labels
    GROUP BY repository_id, issue_id
)
SELECT
    i.repository_id,
    i.id AS issue_id,
    i.number AS issue_number,
    i.title,
    i.body,
    i.state,
    i.state_reason,
    i.author,
    i.author_association,
    i.html_url,
    i.created_at,
    i.updated_at,
    i.closed_at,
    COALESCE(ls.label_count, 0) AS label_count,
    COALESCE(ls.label_names, ARRAY[]::text[])
        AS label_names,
    COALESCE(ls.area_labels, ARRAY[]::text[])
        AS area_labels,
    COALESCE(ls.provider_labels, ARRAY[]::text[])
        AS provider_labels,
    COALESCE(ls.kind_labels, ARRAY[]::text[])
        AS kind_labels,
    (d.resource_id IS NOT NULL)
        AS is_documentation_related,
    c.expected_comments,
    c.stored_comments,
    c.human_comments,
    c.bot_comments,
    c.unknown_comments,
    c.unique_human_authors,
    c.conversation_status,
    c.first_comment_at,
    c.last_comment_at,
    c.latest_comment_update,
    l.open_age_days,
    l.closure_duration_days,
    l.days_since_update
FROM public.issues AS i
LEFT JOIN label_summary AS ls
    ON i.repository_id = ls.repository_id
    AND i.id = ls.issue_id
LEFT JOIN analytics.issue_conversation AS c
    ON i.repository_id = c.repository_id
    AND i.id = c.issue_id
LEFT JOIN analytics.issue_lifecycle AS l
    ON i.repository_id = l.repository_id
    AND i.id = l.issue_id
LEFT JOIN analytics.documentation_activity AS d
    ON i.repository_id = d.repository_id
    AND i.id = d.resource_id
    AND d.resource_type = 'issue';