
BEGIN;

CREATE TABLE IF NOT EXISTS repositories (
    id BIGINT PRIMARY KEY,
    full_name TEXT NOT NULL UNIQUE,
    description TEXT,
    html_url TEXT NOT NULL,
    default_branch TEXT,
    stars_count INTEGER,
    forks_count INTEGER,
    open_issues_count INTEGER,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    raw_data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS issues (
    id BIGINT PRIMARY KEY,
    repository_id BIGINT NOT NULL
        REFERENCES repositories(id),
    number INTEGER NOT NULL,
    title TEXT NOT NULL,
    body TEXT,
    state TEXT NOT NULL,
    state_reason TEXT,
    author TEXT,
    author_association TEXT,
    labels JSONB NOT NULL DEFAULT '[]'::JSONB,
    comments_count INTEGER,
    html_url TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    closed_at TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    raw_data JSONB NOT NULL,
    UNIQUE (repository_id, number)
);

CREATE TABLE IF NOT EXISTS pull_requests (
    id BIGINT PRIMARY KEY,
    repository_id BIGINT NOT NULL
        REFERENCES repositories(id),
    number INTEGER NOT NULL,
    title TEXT NOT NULL,
    body TEXT,
    state TEXT NOT NULL,
    author TEXT,
    author_association TEXT,
    labels JSONB NOT NULL DEFAULT '[]'::JSONB,
    draft BOOLEAN,
    base_branch TEXT,
    head_branch TEXT,
    html_url TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    closed_at TIMESTAMPTZ,
    merged_at TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    raw_data JSONB NOT NULL,
    UNIQUE (repository_id, number)
);

CREATE TABLE IF NOT EXISTS comments (
    id BIGINT PRIMARY KEY,
    repository_id BIGINT NOT NULL
        REFERENCES repositories(id),
    issue_number INTEGER NOT NULL,
    body TEXT,
    author TEXT,
    author_association TEXT,
    html_url TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    raw_data JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_comments_repository_issue ON comments (repository_id, issue_number);

COMMIT;
