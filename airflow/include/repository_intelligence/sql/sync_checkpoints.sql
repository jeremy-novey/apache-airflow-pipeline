
BEGIN;

CREATE TABLE IF NOT EXISTS sync_checkpoints (
    repository_id BIGINT NOT NULL
        REFERENCES repositories(id),

    resource_type TEXT NOT NULL
        CHECK (
            resource_type IN (
                'issues',
                'pull_requests',
                'comments'
            )
        ),

    last_synced_at TIMESTAMPTZ,

    last_run_started_at TIMESTAMPTZ,
    last_run_completed_at TIMESTAMPTZ,

    backfill_completed BOOLEAN NOT NULL
        DEFAULT FALSE,

    status TEXT NOT NULL
        DEFAULT 'pending'
        CHECK (
            status IN (
                'pending',
                'running',
                'success',
                'failed'
            )
        ),

    records_processed INTEGER NOT NULL
        DEFAULT 0
        CHECK (records_processed >= 0),

    error_message TEXT,

    updated_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    PRIMARY KEY (
        repository_id,
        resource_type
    )
);

COMMIT;
