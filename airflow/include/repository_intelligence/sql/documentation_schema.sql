BEGIN;

CREATE TABLE IF NOT EXISTS documentation_versions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    package TEXT NOT NULL,
    version TEXT NOT NULL,
    base_url TEXT NOT NULL,
    discovered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_discovered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (package, version),
    CHECK (version NOT IN ('stable', 'latest', 'main'))
);

CREATE TABLE IF NOT EXISTS documentation_acquisition_runs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id BIGINT NOT NULL
        REFERENCES documentation_versions(id),
    status TEXT NOT NULL DEFAULT 'running',
    expected_documents INTEGER NOT NULL,
    processed_documents INTEGER NOT NULL DEFAULT 0,
    new_documents INTEGER NOT NULL DEFAULT 0,
    new_revisions INTEGER NOT NULL DEFAULT 0,
    unchanged_documents INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    UNIQUE (id, version_id),
    CHECK (status IN ('running', 'success', 'failed')),
    CHECK (expected_documents > 0),
    CHECK (processed_documents >= 0),
    CHECK (processed_documents <= expected_documents),
    CHECK (new_documents >= 0),
    CHECK (new_revisions >= 0),
    CHECK (unchanged_documents >= 0),
    CHECK (new_documents <= new_revisions),
    CHECK (
        processed_documents =
        new_revisions + unchanged_documents
    ),
    CHECK (
        (status = 'running' AND completed_at IS NULL)
        OR
        (status IN ('success', 'failed')
            AND completed_at IS NOT NULL)
    ),
    CHECK (
        status <> 'success'
        OR processed_documents = expected_documents
    )
);

CREATE TABLE IF NOT EXISTS documentation_documents (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id BIGINT NOT NULL
        REFERENCES documentation_versions(id),
    document_path TEXT NOT NULL,
    source_filename TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    is_generated_api BOOLEAN NOT NULL DEFAULT FALSE,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (version_id, document_path),
    UNIQUE (id, version_id)
);

CREATE TABLE IF NOT EXISTS documentation_revisions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id BIGINT NOT NULL,
    version_id BIGINT NOT NULL,
    acquisition_run_id BIGINT NOT NULL,
    content_html TEXT NOT NULL,
    content_text TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (document_id, version_id)
        REFERENCES documentation_documents(id, version_id),
    FOREIGN KEY (acquisition_run_id, version_id)
        REFERENCES documentation_acquisition_runs(id, version_id),
    CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    CHECK (LENGTH(TRIM(content_html)) > 0),
    CHECK (LENGTH(TRIM(content_text)) > 0)
);

CREATE INDEX IF NOT EXISTS idx_documentation_revisions_latest
    ON documentation_revisions (
        document_id,
        retrieved_at DESC,
        id DESC
    );

CREATE INDEX IF NOT EXISTS idx_documentation_revisions_hash
    ON documentation_revisions (document_id, content_hash);

CREATE INDEX IF NOT EXISTS idx_documentation_revisions_run
    ON documentation_revisions (acquisition_run_id);

CREATE INDEX IF NOT EXISTS idx_documentation_acquisition_runs_version
    ON documentation_acquisition_runs (
        version_id,
        started_at DESC
    );

CREATE UNIQUE INDEX IF NOT EXISTS idx_documentation_active_run
    ON documentation_acquisition_runs (version_id)
    WHERE status = 'running';

CREATE UNIQUE INDEX IF NOT EXISTS
    idx_documentation_documents_identity
    ON documentation_documents (
        id,
        version_id,
        document_path
    );

CREATE UNIQUE INDEX IF NOT EXISTS
    idx_documentation_revisions_identity
    ON documentation_revisions (
        id,
        document_id,
        version_id
    );

CREATE TABLE IF NOT EXISTS documentation_acquisition_items (
    acquisition_run_id BIGINT NOT NULL,
    version_id BIGINT NOT NULL,
    document_path TEXT NOT NULL,
    document_id BIGINT,
    revision_id BIGINT,
    processed_at TIMESTAMPTZ,

    PRIMARY KEY (
        acquisition_run_id,
        document_path
    ),

    FOREIGN KEY (acquisition_run_id, version_id)
        REFERENCES documentation_acquisition_runs (
            id,
            version_id
        ),

    FOREIGN KEY (document_id, version_id, document_path)
        REFERENCES documentation_documents (
            id,
            version_id,
            document_path
        ),

    FOREIGN KEY (revision_id, document_id, version_id)
        REFERENCES documentation_revisions (
            id,
            document_id,
            version_id
        ),

    CHECK (LENGTH(TRIM(document_path)) > 0),

    CHECK (
        (
            document_id IS NULL
            AND revision_id IS NULL
            AND processed_at IS NULL
        )
        OR
        (
            document_id IS NOT NULL
            AND revision_id IS NOT NULL
            AND processed_at IS NOT NULL
        )
    )
);

CREATE INDEX IF NOT EXISTS
    idx_documentation_acquisition_items_revision
    ON documentation_acquisition_items (revision_id);

CREATE INDEX IF NOT EXISTS
    idx_documentation_acquisition_items_pending
    ON documentation_acquisition_items (
        acquisition_run_id,
        document_path
    )
    WHERE processed_at IS NULL;

COMMIT;