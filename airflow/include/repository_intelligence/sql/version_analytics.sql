BEGIN;

CREATE OR REPLACE VIEW analytics.issue_versions AS
WITH extracted AS (
    SELECT
        repository_id,
        issue_id,
        issue_number,
        body,
        NULLIF(
            BTRIM(
                (REGEXP_MATCH(
                    body,
                    '(?im)^#{1,6}[ \t]+Apache Airflow version[ \t]*\r?\n[[:space:]]*([^\r\n]+)'
                ))[1]
            ),
            ''
        ) AS raw_version
    FROM analytics.issue_summary
),
supplemental AS (
    SELECT
        repository_id,
        issue_id,
        issue_number,
        raw_version,
        CASE
            WHEN raw_version ~* '^Other Airflow (2/3|2|3) version'
            THEN NULLIF(
                BTRIM(
                    (REGEXP_MATCH(
                        body,
                        '(?im)^#{1,6}[ \t]+If "Other Airflow '
                        || (REGEXP_MATCH(
                            raw_version,
                            '(?i)Other Airflow (2/3|2|3) version'
                        ))[1]
                        || ' version" selected, which one\?[ \t]*\r?\n[[:space:]]*([^\r\n]+)'
                    ))[1]
                ),
                ''
            )
            ELSE NULL
        END AS supplemental_version
    FROM extracted
),
resolved AS (
    SELECT
        *,
        CASE
            WHEN raw_version ~* '^Other Airflow (2/3|2|3) version'
                THEN supplemental_version
            ELSE raw_version
        END AS reported_version
    FROM supplemental
),
classified AS (
    SELECT
        *,
        CASE
            WHEN reported_version IS NULL
                OR LOWER(reported_version) IN (
                    '', '_no response_', 'n/a', 'na', 'none', 'unknown'
                )
                OR reported_version ~ '^#'
                THEN 'missing'
            WHEN reported_version ~ '^[0-9]+\.[0-9]+\.[0-9]+$'
                THEN 'release'
            WHEN reported_version ~* '^[0-9]+\.[0-9]+\.[0-9]+(a|b|rc)[0-9]+$'
                THEN 'prerelease'
            WHEN reported_version ~* '^[0-9]+\.(?:[0-9]+\.)?x$'
                THEN 'release_family'
            WHEN reported_version ~ '^[0-9]+(\.[0-9]+){0,2}\+$'
                THEN 'version_range'
            WHEN reported_version ~* '^main( \(development\))?$'
                THEN 'development'
            WHEN reported_version ~* '^v?[0-9]+-[0-9]+-test$'
                THEN 'release_branch'
            WHEN reported_version ~ '[[:space:]]'
                THEN 'complex'
            ELSE 'unrecognized'
        END AS version_class
    FROM resolved
),
normalized AS (
    SELECT
        *,
        CASE
            WHEN version_class = 'development'
                THEN 'main'
            WHEN version_class IN (
                'release',
                'prerelease',
                'release_family',
                'version_range',
                'release_branch'
            )
                THEN LOWER(reported_version)
            ELSE NULL
        END AS normalized_version,
        CASE
            WHEN version_class = 'missing'
                THEN 'missing'
            WHEN raw_version ~* '^Other Airflow (2/3|2|3) version'
                THEN 'supplemental'
            ELSE 'primary'
        END AS version_source
    FROM classified
)
SELECT
    repository_id,
    issue_id,
    issue_number,
    raw_version,
    supplemental_version,
    reported_version,
    normalized_version,
    version_class,
    version_source,
    CASE
        WHEN version_class IN (
            'release', 'prerelease', 'release_family', 'version_range'
        )
            THEN (REGEXP_MATCH(
                normalized_version,
                '^([0-9]+)'
            ))[1]::integer
        WHEN version_class = 'release_branch'
            THEN (REGEXP_MATCH(
                normalized_version,
                '^v?([0-9]+)-'
            ))[1]::integer
        ELSE NULL
    END AS major_version,
    CASE
        WHEN version_class IN (
            'release', 'prerelease', 'release_family', 'version_range'
        )
            THEN (REGEXP_MATCH(
                normalized_version,
                '^[0-9]+\.([0-9]+)'
            ))[1]::integer
        WHEN version_class = 'release_branch'
            THEN (REGEXP_MATCH(
                normalized_version,
                '^v?[0-9]+-([0-9]+)-'
            ))[1]::integer
        ELSE NULL
    END AS minor_version
FROM normalized;

COMMIT;