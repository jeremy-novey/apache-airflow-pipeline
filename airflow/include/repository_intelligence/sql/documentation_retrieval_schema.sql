BEGIN;

-- Serialize first installation and replay. Keep an applied migration unchanged.
SELECT pg_advisory_xact_lock(741004, 1);
DO $retrieval_storage_v1$
BEGIN
IF to_regclass('public.retrieval_schema_installation') IS NOT NULL THEN
    IF NOT EXISTS (SELECT 1 FROM public.retrieval_schema_installation WHERE version = 1) THEN
        RAISE EXCEPTION 'Unexpected retrieval schema installation marker';
    END IF;
    RETURN;
END IF;

-- Historical rows had no immutable URL observation. Leave those URLs unknown.
ALTER TABLE documentation_acquisition_items
    ADD COLUMN IF NOT EXISTS observed_url text CHECK (btrim(observed_url) <> '');

CREATE FUNCTION retrieval_protect_source_url() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'INSERT' AND OLD.processed_at IS NOT NULL AND
       (TG_OP = 'DELETE' OR NEW IS DISTINCT FROM OLD) THEN
        RAISE EXCEPTION 'Observed citation URL is immutable' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    IF NEW.processed_at IS NOT NULL AND (TG_OP = 'INSERT' OR OLD.processed_at IS NULL) THEN
        SELECT url INTO STRICT NEW.observed_url
        FROM documentation_documents WHERE id = NEW.document_id;
    ELSIF NEW.processed_at IS NULL AND NEW.observed_url IS NOT NULL THEN
        RAISE EXCEPTION 'Pending manifest item cannot have an observed URL' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER retrieval_observed_url
BEFORE INSERT OR UPDATE OR DELETE ON documentation_acquisition_items
FOR EACH ROW EXECUTE FUNCTION retrieval_protect_source_url();

CREATE FUNCTION retrieval_protect_resource_identity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.url, NEW.version_id) IS DISTINCT FROM (OLD.url, OLD.version_id) THEN
        RAISE EXCEPTION 'Specification resource identity is immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER retrieval_specification_url
BEFORE UPDATE ON documentation_openapi_resources
FOR EACH ROW EXECUTE FUNCTION retrieval_protect_resource_identity();

CREATE TABLE retrieval_extraction_profile (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('html', 'openapi')),
    fingerprint text NOT NULL UNIQUE CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
    implementation_digest text NOT NULL CHECK (implementation_digest ~ '^[0-9a-f]{64}$'),
    algorithm_version text NOT NULL CHECK (btrim(algorithm_version) <> ''),
    parser text NOT NULL CHECK (btrim(parser) <> ''),
    parser_version text NOT NULL CHECK (btrim(parser_version) <> ''),
    config jsonb NOT NULL CHECK (jsonb_typeof(config) = 'object'),
    UNIQUE (id, kind)
);

CREATE TABLE retrieval_search_profile (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fingerprint text NOT NULL UNIQUE CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
    text_config regconfig NOT NULL,
    settings jsonb NOT NULL CHECK (jsonb_typeof(settings) = 'object')
);

CREATE FUNCTION retrieval_reject_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is immutable', TG_TABLE_NAME USING ERRCODE = '23514';
END $$;

CREATE TRIGGER retrieval_extraction_profile_immutable BEFORE UPDATE OR DELETE
ON retrieval_extraction_profile FOR EACH ROW EXECUTE FUNCTION retrieval_reject_mutation();
CREATE TRIGGER retrieval_search_profile_immutable BEFORE UPDATE OR DELETE
ON retrieval_search_profile FOR EACH ROW EXECUTE FUNCTION retrieval_reject_mutation();

CREATE TABLE retrieval_extraction_attempt (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    profile_id bigint NOT NULL,
    kind text NOT NULL,
    html_revision_id bigint REFERENCES documentation_revisions,
    openapi_revision_id bigint REFERENCES documentation_openapi_revisions,
    git_commit text NOT NULL CHECK (git_commit ~ '^([0-9a-f]{40}|[0-9a-f]{64})$'),
    implementation_dirty boolean NOT NULL,
    status text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'completed', 'reused', 'failed')),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at timestamptz,
    error_detail text,
    FOREIGN KEY (profile_id, kind) REFERENCES retrieval_extraction_profile (id, kind),
    CHECK ((kind = 'html' AND html_revision_id IS NOT NULL AND openapi_revision_id IS NULL)
        OR (kind = 'openapi' AND openapi_revision_id IS NOT NULL AND html_revision_id IS NULL)),
    CHECK ((status = 'running') = (finished_at IS NULL))
);

CREATE TABLE retrieval_extraction (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    attempt_id integer NOT NULL UNIQUE REFERENCES retrieval_extraction_attempt,
    profile_id bigint NOT NULL REFERENCES retrieval_extraction_profile,
    html_revision_id bigint REFERENCES documentation_revisions,
    openapi_revision_id bigint REFERENCES documentation_openapi_revisions,
    output_digest text NOT NULL CHECK (output_digest ~ '^[0-9a-f]{64}$'),
    sealed_at timestamptz,
    CHECK (num_nonnulls(html_revision_id, openapi_revision_id) = 1),
    UNIQUE (profile_id, html_revision_id),
    UNIQUE (profile_id, openapi_revision_id)
);

CREATE TABLE retrieval_unit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    extraction_id bigint NOT NULL REFERENCES retrieval_extraction,
    unit_key text COLLATE "C" NOT NULL CHECK (unit_key <> ''),
    kind text NOT NULL CHECK (kind IN ('narrative', 'configuration', 'python_symbol', 'openapi_operation')),
    parent_id bigint,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    title text NOT NULL,
    locator text NOT NULL CHECK (locator <> ''),
    anchor text,
    aliases text[] NOT NULL DEFAULT '{}',
    searchable boolean NOT NULL DEFAULT true,
    subject_release text,
    subject_date date,
    metadata jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(metadata) = 'object'),
    UNIQUE (id, extraction_id),
    UNIQUE (extraction_id, unit_key),
    UNIQUE (extraction_id, ordinal),
    FOREIGN KEY (parent_id, extraction_id) REFERENCES retrieval_unit (id, extraction_id),
    CHECK (parent_id IS DISTINCT FROM id),
    CHECK (kind = 'narrative' OR (subject_release IS NULL AND subject_date IS NULL))
);

CREATE TABLE retrieval_block (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    extraction_id bigint NOT NULL,
    owner_id bigint NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    kind text NOT NULL CHECK (kind <> ''),
    locator text NOT NULL CHECK (locator <> ''),
    local_text text NOT NULL,
    display_payload jsonb NOT NULL,
    provenance jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(provenance) = 'object'),
    UNIQUE (id, extraction_id),
    UNIQUE (owner_id, ordinal),
    FOREIGN KEY (owner_id, extraction_id) REFERENCES retrieval_unit (id, extraction_id)
);

CREATE TABLE retrieval_shared_body (
    extraction_id bigint NOT NULL,
    symbol_id bigint NOT NULL,
    block_id bigint NOT NULL,
    PRIMARY KEY (symbol_id, block_id),
    FOREIGN KEY (symbol_id, extraction_id) REFERENCES retrieval_unit (id, extraction_id),
    FOREIGN KEY (block_id, extraction_id) REFERENCES retrieval_block (id, extraction_id)
);

CREATE TABLE retrieval_literal (
    extraction_id bigint NOT NULL,
    unit_id bigint NOT NULL,
    block_id bigint NOT NULL,
    locator text NOT NULL CHECK (locator <> ''),
    literal_text text NOT NULL CHECK (literal_text <> ''),
    PRIMARY KEY (unit_id, block_id, locator),
    FOREIGN KEY (unit_id, extraction_id) REFERENCES retrieval_unit (id, extraction_id),
    FOREIGN KEY (block_id, extraction_id) REFERENCES retrieval_block (id, extraction_id)
);

CREATE TABLE retrieval_chunk (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    extraction_id bigint NOT NULL,
    unit_id bigint NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    indexed_text text NOT NULL,
    local_length integer NOT NULL CHECK (local_length >= 0),
    indexed_length integer GENERATED ALWAYS AS (char_length(indexed_text)) STORED,
    UNIQUE (id, extraction_id),
    UNIQUE (unit_id, ordinal),
    FOREIGN KEY (unit_id, extraction_id) REFERENCES retrieval_unit (id, extraction_id),
    CHECK (indexed_length >= local_length)
);

CREATE TABLE retrieval_chunk_slice (
    extraction_id bigint NOT NULL,
    chunk_id bigint NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    block_id bigint NOT NULL,
    attribution text NOT NULL CHECK (attribution IN ('local', 'inherited', 'shared', 'expanded_reference')),
    start_char integer NOT NULL CHECK (start_char >= 0),
    end_char integer NOT NULL CHECK (end_char > start_char),
    PRIMARY KEY (chunk_id, ordinal),
    FOREIGN KEY (chunk_id, extraction_id) REFERENCES retrieval_chunk (id, extraction_id),
    FOREIGN KEY (block_id, extraction_id) REFERENCES retrieval_block (id, extraction_id)
);

CREATE TABLE retrieval_identifier (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    extraction_id bigint NOT NULL,
    unit_id bigint NOT NULL,
    block_id bigint,
    kind text COLLATE "C" NOT NULL CHECK (kind <> ''),
    context_key text COLLATE "C" NOT NULL DEFAULT '',
    value text COLLATE "C" NOT NULL CHECK (value <> ''),
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    attribution text NOT NULL CHECK (attribution IN ('local', 'inherited', 'shared', 'expanded_reference')),
    locator text NOT NULL CHECK (locator <> ''),
    UNIQUE (unit_id, ordinal),
    FOREIGN KEY (unit_id, extraction_id) REFERENCES retrieval_unit (id, extraction_id),
    FOREIGN KEY (block_id, extraction_id) REFERENCES retrieval_block (id, extraction_id),
    CHECK (kind <> 'configuration_key' OR btrim(context_key) <> '')
);
CREATE INDEX retrieval_identifier_lookup ON retrieval_identifier (md5(value));
CREATE INDEX retrieval_unit_parent ON retrieval_unit (parent_id) WHERE parent_id IS NOT NULL;
CREATE INDEX retrieval_unit_extraction ON retrieval_unit (extraction_id);

CREATE TABLE retrieval_coverage (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    extraction_id bigint NOT NULL REFERENCES retrieval_extraction,
    locator text NOT NULL CHECK (locator <> ''),
    diagnostic_key text NOT NULL CHECK (diagnostic_key <> ''),
    outcome text NOT NULL CHECK (outcome IN ('extracted', 'excluded', 'unsupported', 'failed')),
    substantive boolean NOT NULL,
    evidence_digest text NOT NULL CHECK (evidence_digest ~ '^[0-9a-f]{64}$'),
    recovered_content jsonb,
    detail jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(detail) = 'object'),
    UNIQUE (extraction_id, locator, diagnostic_key),
    UNIQUE (id, evidence_digest)
);

CREATE TABLE retrieval_coverage_exception (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    coverage_id bigint NOT NULL,
    evidence_digest text NOT NULL,
    reviewer text NOT NULL CHECK (btrim(reviewer) <> ''),
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    approved_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (coverage_id, evidence_digest) REFERENCES retrieval_coverage (id, evidence_digest)
);
CREATE INDEX retrieval_exception_coverage ON retrieval_coverage_exception (coverage_id);
CREATE TRIGGER retrieval_exception_immutable BEFORE UPDATE OR DELETE
ON retrieval_coverage_exception FOR EACH ROW EXECUTE FUNCTION retrieval_reject_mutation();

CREATE TABLE retrieval_generation (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id bigint NOT NULL,
    acquisition_id bigint NOT NULL,
    html_profile_id bigint NOT NULL,
    openapi_profile_id bigint NOT NULL,
    html_kind text GENERATED ALWAYS AS ('html'::text) STORED,
    openapi_kind text GENERATED ALWAYS AS ('openapi'::text) STORED,
    status text NOT NULL DEFAULT 'building' CHECK (status IN ('building', 'validated', 'failed')),
    manifest_digest text CHECK (manifest_digest ~ '^[0-9a-f]{64}$'),
    validation_detail jsonb,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at timestamptz,
    first_published_at timestamptz,
    FOREIGN KEY (acquisition_id, version_id) REFERENCES documentation_acquisition_runs (id, version_id),
    FOREIGN KEY (html_profile_id, html_kind) REFERENCES retrieval_extraction_profile (id, kind),
    FOREIGN KEY (openapi_profile_id, openapi_kind) REFERENCES retrieval_extraction_profile (id, kind),
    UNIQUE (id, version_id),
    CHECK ((status = 'building') = (finished_at IS NULL)),
    CHECK (status <> 'validated' OR
        (manifest_digest IS NOT NULL AND jsonb_typeof(validation_detail) IS NOT DISTINCT FROM 'object')),
    CHECK (first_published_at IS NULL OR status = 'validated')
);

CREATE TABLE retrieval_generation_member (
    generation_id integer NOT NULL REFERENCES retrieval_generation,
    extraction_id bigint NOT NULL REFERENCES retrieval_extraction,
    PRIMARY KEY (generation_id, extraction_id)
);

CREATE TABLE retrieval_publication (
    version_id bigint PRIMARY KEY,
    generation_id integer NOT NULL,
    published_at timestamptz NOT NULL,
    FOREIGN KEY (generation_id, version_id) REFERENCES retrieval_generation (id, version_id)
);
CREATE INDEX retrieval_generation_history ON retrieval_generation (version_id, acquisition_id, id);

CREATE TABLE retrieval_evaluation (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    generation_id integer NOT NULL REFERENCES retrieval_generation,
    search_profile_id bigint NOT NULL REFERENCES retrieval_search_profile,
    dataset_version text NOT NULL,
    judgment_version text NOT NULL,
    split text NOT NULL CHECK (split IN ('development', 'held_out')),
    runtime_metadata jsonb NOT NULL CHECK (jsonb_typeof(runtime_metadata) = 'object'),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE retrieval_evaluation_query (
    evaluation_id bigint NOT NULL REFERENCES retrieval_evaluation,
    query_key text NOT NULL,
    query_input jsonb NOT NULL CHECK (jsonb_typeof(query_input) = 'object'),
    PRIMARY KEY (evaluation_id, query_key)
);

CREATE TABLE retrieval_evaluation_hit (
    evaluation_id bigint NOT NULL,
    query_key text NOT NULL,
    rank integer NOT NULL CHECK (rank > 0),
    chunk_id bigint NOT NULL REFERENCES retrieval_chunk,
    score double precision,
    PRIMARY KEY (evaluation_id, query_key, rank),
    FOREIGN KEY (evaluation_id, query_key) REFERENCES retrieval_evaluation_query
);

CREATE VIEW retrieval_expected_revision AS
SELECT acquisition_run_id AS acquisition_id, 'html'::text AS kind, revision_id
FROM documentation_acquisition_items
UNION
SELECT acquisition_run_id, 'openapi', revision_id FROM documentation_openapi_observations;

CREATE VIEW retrieval_current_publication AS
SELECT v.id AS version_id, v.package, v.version, a.id AS acquisition_id, g.id AS generation_id
FROM documentation_versions v
LEFT JOIN LATERAL (
    SELECT id FROM documentation_acquisition_runs
    WHERE version_id = v.id AND status = 'success' AND includes_openapi
    ORDER BY completed_at DESC, id DESC LIMIT 1
) a ON true
LEFT JOIN retrieval_publication p ON p.version_id = v.id
LEFT JOIN retrieval_generation g ON g.id = p.generation_id
    AND g.acquisition_id = a.id AND g.status = 'validated';

CREATE VIEW retrieval_generation_coverage AS
SELECT g.id AS generation_id, r.kind, r.revision_id, e.id AS extraction_id,
       m.extraction_id IS NOT NULL AS included
FROM retrieval_generation g
JOIN retrieval_expected_revision r ON r.acquisition_id = g.acquisition_id
LEFT JOIN retrieval_extraction e ON e.sealed_at IS NOT NULL
    AND ((r.kind = 'html' AND e.html_revision_id = r.revision_id AND e.profile_id = g.html_profile_id)
      OR (r.kind = 'openapi' AND e.openapi_revision_id = r.revision_id AND e.profile_id = g.openapi_profile_id))
LEFT JOIN retrieval_generation_member m ON m.generation_id = g.id AND m.extraction_id = e.id;

CREATE FUNCTION retrieval_guard_extraction() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE attempt retrieval_extraction_attempt;
BEGIN
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND OLD.sealed_at IS NOT NULL) THEN
        RAISE EXCEPTION 'Completed extraction is immutable' USING ERRCODE = '23514';
    END IF;
    SELECT * INTO STRICT attempt FROM retrieval_extraction_attempt WHERE id = NEW.attempt_id FOR UPDATE;
    IF attempt.status <> 'running' OR NEW.profile_id <> attempt.profile_id
        OR NEW.html_revision_id IS DISTINCT FROM attempt.html_revision_id
        OR NEW.openapi_revision_id IS DISTINCT FROM attempt.openapi_revision_id THEN
        RAISE EXCEPTION 'Extraction does not match its running attempt' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'INSERT' AND NEW.sealed_at IS NOT NULL THEN
        RAISE EXCEPTION 'Extraction must be populated before sealing' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'UPDATE' AND (to_jsonb(NEW) - 'sealed_at') IS DISTINCT FROM (to_jsonb(OLD) - 'sealed_at') THEN
        RAISE EXCEPTION 'Extraction identity is immutable' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.sealed_at IS NOT NULL AND (
        NOT EXISTS (SELECT 1 FROM retrieval_coverage WHERE extraction_id = NEW.id)
        OR EXISTS (
            SELECT 1 FROM retrieval_unit u WHERE u.extraction_id = NEW.id
            AND u.searchable <> EXISTS (SELECT 1 FROM retrieval_chunk WHERE unit_id = u.id)
        )
        OR EXISTS (
            SELECT 1 FROM retrieval_chunk c
            LEFT JOIN LATERAL (
                SELECT count(*) AS slices, COALESCE(char_length(string_agg(
                    substring(b.local_text FROM s.start_char + 1 FOR s.end_char - s.start_char),
                    E'\n' ORDER BY s.ordinal) FILTER (WHERE s.attribution = 'local')), 0) AS local_length
                FROM retrieval_chunk_slice s JOIN retrieval_block b ON b.id = s.block_id
                WHERE s.chunk_id = c.id
            ) p ON true
            WHERE c.extraction_id = NEW.id AND (p.slices = 0 OR p.local_length <> c.local_length)
        )
    ) THEN
        RAISE EXCEPTION 'Extraction has incomplete coverage or passage accounting' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER retrieval_extraction_guard BEFORE INSERT OR UPDATE OR DELETE ON retrieval_extraction
FOR EACH ROW EXECUTE FUNCTION retrieval_guard_extraction();

CREATE FUNCTION retrieval_guard_output() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE output_id bigint;
DECLARE sealed timestamptz;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'Extraction evidence is append-only' USING ERRCODE = '23514';
    END IF;
    output_id := NEW.extraction_id;
    SELECT sealed_at INTO sealed FROM retrieval_extraction WHERE id = output_id FOR UPDATE;
    IF sealed IS NOT NULL THEN
        RAISE EXCEPTION 'Completed extraction does not accept more evidence' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

DO $$
DECLARE relation text;
BEGIN
    FOREACH relation IN ARRAY ARRAY['retrieval_unit', 'retrieval_block',
        'retrieval_shared_body', 'retrieval_literal', 'retrieval_chunk',
        'retrieval_chunk_slice', 'retrieval_identifier', 'retrieval_coverage']
    LOOP
        EXECUTE format('CREATE TRIGGER retrieval_output_guard BEFORE INSERT OR UPDATE OR DELETE ON %I
                        FOR EACH ROW EXECUTE FUNCTION retrieval_guard_output()', relation);
    END LOOP;
END $$;

CREATE FUNCTION retrieval_check_slice() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE body retrieval_block;
DECLARE result_unit bigint;
BEGIN
    SELECT * INTO STRICT body FROM retrieval_block WHERE id = NEW.block_id;
    SELECT unit_id INTO STRICT result_unit FROM retrieval_chunk WHERE id = NEW.chunk_id;
    IF NEW.end_char > char_length(body.local_text)
       OR (NEW.attribution = 'local' AND body.owner_id <> result_unit)
       OR (NEW.attribution = 'shared' AND NOT EXISTS (
           SELECT 1 FROM retrieval_shared_body WHERE symbol_id = result_unit AND block_id = body.id
       )) THEN
        RAISE EXCEPTION 'Invalid slice range or evidence owner' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER retrieval_slice_range BEFORE INSERT ON retrieval_chunk_slice
FOR EACH ROW EXECUTE FUNCTION retrieval_check_slice();

CREATE FUNCTION retrieval_check_shared_body() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM retrieval_unit WHERE id = NEW.symbol_id AND kind = 'python_symbol') THEN
        RAISE EXCEPTION 'Shared description must attribute a Python symbol' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER retrieval_shared_body_kind BEFORE INSERT ON retrieval_shared_body
FOR EACH ROW EXECUTE FUNCTION retrieval_check_shared_body();

CREATE FUNCTION retrieval_check_identifier() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.attribution = 'local' AND NEW.block_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM retrieval_block WHERE id = NEW.block_id AND owner_id = NEW.unit_id
    )) OR (NEW.attribution = 'shared' AND NOT EXISTS (
        SELECT 1 FROM retrieval_shared_body WHERE symbol_id = NEW.unit_id AND block_id = NEW.block_id
    )) THEN
        RAISE EXCEPTION 'Identifier occurrence has no matching evidence attribution' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER retrieval_identifier_attribution BEFORE INSERT ON retrieval_identifier
FOR EACH ROW EXECUTE FUNCTION retrieval_check_identifier();

CREATE FUNCTION retrieval_guard_attempt() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' OR OLD.status <> 'running'
       OR (to_jsonb(NEW) - ARRAY['status','finished_at','error_detail']) IS DISTINCT FROM
          (to_jsonb(OLD) - ARRAY['status','finished_at','error_detail']) THEN
        RAISE EXCEPTION 'Extraction attempt provenance is immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.status = 'completed' AND NOT EXISTS (
        SELECT 1 FROM retrieval_extraction WHERE attempt_id = NEW.id AND sealed_at IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Attempt has no sealed output' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER retrieval_attempt_guard BEFORE UPDATE OR DELETE ON retrieval_extraction_attempt
FOR EACH ROW EXECUTE FUNCTION retrieval_guard_attempt();

CREATE FUNCTION retrieval_require_completed_output() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM retrieval_extraction e JOIN retrieval_extraction_attempt a ON a.id = e.attempt_id
        WHERE e.id = NEW.id AND e.sealed_at IS NOT NULL AND a.status = 'completed'
    ) THEN
        RAISE EXCEPTION 'Extraction must be sealed with its completed attempt before commit'
            USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER retrieval_complete_at_commit AFTER INSERT OR UPDATE ON retrieval_extraction
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION retrieval_require_completed_output();

CREATE FUNCTION retrieval_guard_member() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE generation_status text;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        RAISE EXCEPTION 'Replace membership with explicit delete and insert' USING ERRCODE = '23514';
    END IF;
    SELECT status INTO STRICT generation_status FROM retrieval_generation
    WHERE id = CASE WHEN TG_OP = 'DELETE' THEN OLD.generation_id ELSE NEW.generation_id END FOR UPDATE;
    IF generation_status <> 'building' THEN
        RAISE EXCEPTION 'Generation membership is sealed' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM retrieval_generation_coverage
        WHERE generation_id = NEW.generation_id AND extraction_id = NEW.extraction_id
    ) THEN
        RAISE EXCEPTION 'Output is outside the acquisition or extraction profile' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER retrieval_member_guard BEFORE INSERT OR UPDATE OR DELETE ON retrieval_generation_member
FOR EACH ROW EXECUTE FUNCTION retrieval_guard_member();

CREATE FUNCTION retrieval_guard_generation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Generation history is retained' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'building' OR NEW.first_published_at IS NOT NULL THEN
            RAISE EXCEPTION 'Generation must start building' USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status <> 'building' THEN
        IF OLD.status <> 'validated' OR OLD.first_published_at IS NOT NULL OR NEW.first_published_at IS NULL
           OR (to_jsonb(NEW) - ARRAY['first_published_at','html_kind','openapi_kind'])
              IS DISTINCT FROM
              (to_jsonb(OLD) - ARRAY['first_published_at','html_kind','openapi_kind'])
           OR NOT EXISTS (SELECT 1 FROM retrieval_publication WHERE generation_id = OLD.id) THEN
            RAISE EXCEPTION 'Generation validation is sealed' USING ERRCODE = '23514';
        END IF;
    ELSE
        IF NEW.first_published_at IS NOT NULL OR
           (to_jsonb(NEW) - ARRAY['status','manifest_digest','validation_detail','finished_at','html_kind','openapi_kind'])
           IS DISTINCT FROM
           (to_jsonb(OLD) - ARRAY['status','manifest_digest','validation_detail','finished_at','html_kind','openapi_kind']) THEN
            RAISE EXCEPTION 'Generation inputs are immutable' USING ERRCODE = '23514';
        END IF;
        IF NEW.status = 'validated' AND (
            jsonb_typeof(NEW.validation_detail->'html_audit') IS DISTINCT FROM 'object'
            OR NOT (NEW.validation_detail->'html_audit' ?& ARRAY[
                'unit_distribution','chunk_distribution','unsupported','failures','anchor_diagnostics',
                'oversized','exclusions','zero_chunk_documents','duplicate_ownership','unexplained_candidates'])
            OR NEW.validation_detail->'html_audit'->'duplicate_ownership' IS DISTINCT FROM '0'::jsonb
            OR NEW.validation_detail->'html_audit'->'unexplained_candidates' IS DISTINCT FROM '0'::jsonb
            OR
            NOT EXISTS (SELECT 1 FROM documentation_acquisition_runs WHERE id = NEW.acquisition_id
                        AND status = 'success' AND includes_openapi)
            OR NOT EXISTS (SELECT 1 FROM retrieval_generation_coverage WHERE generation_id = NEW.id)
            OR EXISTS (SELECT 1 FROM retrieval_generation_coverage WHERE generation_id = NEW.id AND NOT included)
            OR EXISTS (
                SELECT resource_id FROM documentation_openapi_observations
                WHERE acquisition_run_id = NEW.acquisition_id
                GROUP BY resource_id HAVING count(DISTINCT revision_id) > 1
            )
            OR EXISTS (
                SELECT 1 FROM retrieval_generation_member m
                JOIN retrieval_coverage c ON c.extraction_id = m.extraction_id
                WHERE m.generation_id = NEW.id AND c.substantive AND c.outcome IN ('unsupported','failed')
                AND NOT EXISTS (SELECT 1 FROM retrieval_coverage_exception x
                    WHERE x.coverage_id = c.id AND NEW.validation_detail->'exception_ids' @> to_jsonb(ARRAY[x.id]))
            )
        ) THEN
            RAISE EXCEPTION 'Generation coverage is incomplete or unapproved' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER retrieval_generation_guard BEFORE INSERT OR UPDATE OR DELETE ON retrieval_generation
FOR EACH ROW EXECUTE FUNCTION retrieval_guard_generation();

CREATE FUNCTION retrieval_guard_publication() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND OLD.version_id <> NEW.version_id) THEN
        RAISE EXCEPTION 'Publication pointers cannot be deleted or moved' USING ERRCODE = '23514';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_locks WHERE pid = pg_backend_pid() AND locktype = 'advisory'
          AND granted AND mode = 'ExclusiveLock' AND classid = 741001
          AND objid::bigint = NEW.version_id AND objsubid = 2
    ) OR NOT EXISTS (
        SELECT 1 FROM retrieval_generation g
        JOIN retrieval_current_publication p ON p.version_id = g.version_id AND p.acquisition_id = g.acquisition_id
        WHERE g.id = NEW.generation_id AND g.version_id = NEW.version_id AND g.status = 'validated'
    ) THEN
        RAISE EXCEPTION 'Publication requires the acquisition lock and a validated current generation'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER retrieval_publication_guard BEFORE INSERT OR UPDATE OR DELETE ON retrieval_publication
FOR EACH ROW EXECUTE FUNCTION retrieval_guard_publication();

CREATE FUNCTION retrieval_check_evaluation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM retrieval_generation
                   WHERE id = NEW.generation_id AND first_published_at IS NOT NULL) THEN
        RAISE EXCEPTION 'Evaluation must pin a published generation' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER retrieval_evaluation_published BEFORE INSERT ON retrieval_evaluation
FOR EACH ROW EXECUTE FUNCTION retrieval_check_evaluation();
CREATE TRIGGER retrieval_evaluation_immutable BEFORE UPDATE OR DELETE ON retrieval_evaluation
FOR EACH ROW EXECUTE FUNCTION retrieval_reject_mutation();
CREATE TRIGGER retrieval_query_immutable BEFORE UPDATE OR DELETE ON retrieval_evaluation_query
FOR EACH ROW EXECUTE FUNCTION retrieval_reject_mutation();

CREATE FUNCTION retrieval_check_hit() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM retrieval_evaluation v
        JOIN retrieval_generation_member m ON m.generation_id = v.generation_id
        JOIN retrieval_chunk c ON c.extraction_id = m.extraction_id
        WHERE v.id = NEW.evaluation_id AND c.id = NEW.chunk_id
    ) THEN
        RAISE EXCEPTION 'Hit does not belong to the pinned generation' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER retrieval_hit_membership BEFORE INSERT ON retrieval_evaluation_hit
FOR EACH ROW EXECUTE FUNCTION retrieval_check_hit();
CREATE TRIGGER retrieval_hit_immutable BEFORE UPDATE OR DELETE ON retrieval_evaluation_hit
FOR EACH ROW EXECUTE FUNCTION retrieval_reject_mutation();

CREATE TABLE retrieval_schema_installation (
    version integer PRIMARY KEY CHECK (version = 1),
    installed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
INSERT INTO retrieval_schema_installation (version) VALUES (1);
END;
$retrieval_storage_v1$;

COMMIT;
