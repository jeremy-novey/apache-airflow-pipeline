BEGIN;

CREATE TABLE IF NOT EXISTS documentation_openapi_resources (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id BIGINT NOT NULL
        REFERENCES documentation_versions(id),
    url TEXT NOT NULL,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (version_id, url),
    UNIQUE (id, version_id),

    CHECK (LENGTH(TRIM(url)) > 0)
);

CREATE TABLE IF NOT EXISTS documentation_openapi_revisions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    resource_id BIGINT NOT NULL,
    version_id BIGINT NOT NULL,
    acquisition_run_id BIGINT NOT NULL,
    openapi_version TEXT NOT NULL,
    api_version TEXT,
    title TEXT,
    path_count INTEGER NOT NULL,
    content_yaml TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (id, resource_id, version_id),

    FOREIGN KEY (resource_id, version_id)
        REFERENCES documentation_openapi_resources (
            id,
            version_id
        ),

    FOREIGN KEY (acquisition_run_id, version_id)
        REFERENCES documentation_acquisition_runs (
            id,
            version_id
        ),

    CHECK (openapi_version LIKE '3.%'),
    CHECK (path_count > 0),
    CHECK (LENGTH(TRIM(content_yaml)) > 0),
    CHECK (content_hash ~ '^[0-9a-f]{64}$')
);

CREATE INDEX IF NOT EXISTS
    idx_documentation_openapi_revisions_latest
    ON documentation_openapi_revisions (
        resource_id,
        retrieved_at DESC,
        id DESC
    );

CREATE INDEX IF NOT EXISTS
    idx_documentation_openapi_revisions_hash
    ON documentation_openapi_revisions (
        resource_id,
        content_hash
    );

CREATE INDEX IF NOT EXISTS
    idx_documentation_openapi_revisions_run
    ON documentation_openapi_revisions (
        acquisition_run_id
    );

CREATE UNIQUE INDEX IF NOT EXISTS
    idx_documentation_acquisition_items_identity
    ON documentation_acquisition_items (
        acquisition_run_id,
        document_path,
        version_id
    );

CREATE TABLE IF NOT EXISTS documentation_openapi_observations (
    acquisition_run_id BIGINT NOT NULL,
    version_id BIGINT NOT NULL,
    document_path TEXT NOT NULL,
    resource_id BIGINT NOT NULL,
    revision_id BIGINT NOT NULL,
    renderer TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (
        acquisition_run_id,
        document_path,
        resource_id
    ),

    FOREIGN KEY (
        acquisition_run_id,
        document_path,
        version_id
    )
        REFERENCES documentation_acquisition_items (
            acquisition_run_id,
            document_path,
            version_id
        ),

    FOREIGN KEY (
        revision_id,
        resource_id,
        version_id
    )
        REFERENCES documentation_openapi_revisions (
            id,
            resource_id,
            version_id
        ),

    CHECK (renderer IN ('swagger', 'redoc'))
);

CREATE INDEX IF NOT EXISTS
    idx_documentation_openapi_observations_revision
    ON documentation_openapi_observations (
        revision_id
    );

ALTER TABLE documentation_acquisition_runs
    ADD COLUMN IF NOT EXISTS
        includes_openapi BOOLEAN NOT NULL DEFAULT FALSE;

COMMIT;