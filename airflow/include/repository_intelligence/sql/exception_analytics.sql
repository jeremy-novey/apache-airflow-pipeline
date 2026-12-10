BEGIN;

-- Extract exception identifiers and messages from issue descriptions.
-- Convert escaped newlines only within the analytical text.

CREATE OR REPLACE VIEW analytics.issue_exceptions AS
WITH prepared AS (
    SELECT
        repository_id,
        issue_id,
        issue_number,
        REPLACE(body, CHR(92) || 'n', CHR(10)) AS prepared_body
    FROM analytics.issue_summary
),
pattern AS (
    SELECT
        '\m((?:[A-Za-z_][A-Za-z0-9_]*\.)*[A-Z][A-Za-z0-9_]*(?:Error|Exception)|Error|Exception)\M[ \t]*:' AS regex
)
SELECT
    p.repository_id,
    p.issue_id,
    p.issue_number,
    m.occurrence_number,
    m.matches[1] AS raw_exception_type,
    BTRIM(
        SPLIT_PART(
            SPLIT_PART(
                SUBSTRING(
                    p.prepared_body FROM REGEXP_INSTR(
                        p.prepared_body,
                        r.regex,
                        1,
                        m.occurrence_number::integer,
                        1
                    )
                ),
                CHR(10),
                1
            ),
            CHR(13),
            1
        )
    ) AS raw_message
FROM prepared p
CROSS JOIN pattern r
CROSS JOIN LATERAL REGEXP_MATCHES(
    p.prepared_body,
    r.regex,
    'g'
) WITH ORDINALITY AS m(matches, occurrence_number);

-- Normalize known exception aliases and superficial message variations.
-- Preserve ambiguous identifiers and distinct library namespaces.

CREATE OR REPLACE VIEW analytics.normalized_exceptions AS
SELECT
    repository_id,
    issue_id,
    issue_number,
    occurrence_number,
    raw_exception_type,
    raw_message,
    CASE raw_exception_type
        WHEN 'json.decoder.JSONDecodeError'
            THEN 'json.JSONDecodeError'
        WHEN 'asyncio.exceptions.CancelledError'
            THEN 'asyncio.CancelledError'
        ELSE raw_exception_type
    END AS exception_type,
    BTRIM(
        REGEXP_REPLACE(
            REGEXP_REPLACE(
                REGEXP_REPLACE(
                    LOWER(raw_message),
                    '\(background on this error at:[^)]*\)',
                    '',
                    'g'
                ),
                '`',
                '',
                'g'
            ),
            '[[:space:]]+',
            ' ',
            'g'
        ),
        ' .'
    ) AS normalized_message,
    raw_exception_type IN ('Error', 'Exception') AS is_generic
FROM analytics.issue_exceptions;


-- Apply targeted classification rules.
-- Fall back to normalized message matching when no rule applies.

CREATE OR REPLACE VIEW analytics.error_signatures AS
WITH classified AS (
    SELECT
        *,
        CASE
            WHEN normalized_message = ''
                THEN 'message_missing'

            WHEN exception_type = 'sqlalchemy.exc.PendingRollbackError'
                AND normalized_message ~
                    'can''t reconnect until (the )?invalid transaction is rolled back'
                THEN 'transaction_reconnect_failure'

            WHEN exception_type = 'sqlalchemy.exc.PendingRollbackError'
                AND normalized_message ~
                    'this session''s transaction has been rolled back due to a previous exception'
                THEN 'session_rollback_after_exception'

            ELSE NULL
        END AS canonical_signature
    FROM analytics.normalized_exceptions
)
SELECT
    repository_id,
    issue_id,
    issue_number,
    occurrence_number,
    raw_exception_type,
    exception_type,
    raw_message,
    normalized_message,
    is_generic,
    canonical_signature,
    COALESCE(
        canonical_signature,
        normalized_message
    ) AS error_signature,
    CASE
        WHEN canonical_signature = 'message_missing'
            THEN 'missing'
        WHEN canonical_signature IS NOT NULL
            THEN 'canonical'
        ELSE 'exact'
    END AS signature_method
FROM classified;


-- Aggregate recurring signatures across distinct issues.
-- Exclude generic exception types and missing messages.

CREATE OR REPLACE VIEW analytics.recurring_errors AS
SELECT
    repository_id,
    exception_type,
    error_signature,
    signature_method,
    COUNT(*) AS occurrences,
    COUNT(DISTINCT issue_id) AS distinct_issues,
    COUNT(DISTINCT normalized_message) AS message_variants,
    ARRAY_AGG(
        DISTINCT issue_number
        ORDER BY issue_number
    ) AS issue_numbers
FROM analytics.error_signatures
WHERE NOT is_generic
    AND signature_method <> 'missing'
GROUP BY
    repository_id,
    exception_type,
    error_signature,
    signature_method
HAVING COUNT(DISTINCT issue_id) >= 2;

COMMIT;