BEGIN;

SELECT pg_advisory_xact_lock(741004, 1);

-- Recheck the build's declared dispositions against the pinned ledger and immutable outputs.
CREATE OR REPLACE VIEW retrieval_verified_viewer_exclusion AS
SELECT DISTINCT g.id AS generation_id, c.id AS coverage_id,
       jsonb_build_object(
           'generation_id', g.id, 'acquisition_id', g.acquisition_id,
           'assembly_policy', 'snapshot-viewer-coverage-v2',
           'html_revision_id', h.html_revision_id, 'html_extraction_id', h.id,
           'html_output_digest', h.output_digest,
           'openapi_revision_id', a.openapi_revision_id, 'openapi_extraction_id', a.id,
           'openapi_output_digest', a.output_digest, 'openapi_resource_id', o.resource_id,
           'document_path', i.document_path, 'coverage_id', c.id, 'locator', c.locator,
           'diagnostic_key', c.diagnostic_key, 'evidence_digest', c.evidence_digest,
           'path_count', r.path_count, 'operation_count', inventory.n
       ) AS evidence
FROM retrieval_generation g
JOIN retrieval_generation_coverage hc ON hc.generation_id = g.id AND hc.kind = 'html' AND hc.included
JOIN retrieval_extraction h ON h.id = hc.extraction_id AND h.profile_id = g.html_profile_id
JOIN retrieval_coverage c ON c.extraction_id = h.id
JOIN documentation_acquisition_items i
  ON i.acquisition_run_id = g.acquisition_id AND i.revision_id = h.html_revision_id
JOIN documentation_openapi_observations o
  ON o.acquisition_run_id = i.acquisition_run_id AND o.document_path = i.document_path
JOIN retrieval_generation_coverage ac ON ac.generation_id = g.id AND ac.kind = 'openapi'
  AND ac.revision_id = o.revision_id AND ac.included
JOIN retrieval_extraction a ON a.id = ac.extraction_id AND a.profile_id = g.openapi_profile_id
JOIN documentation_openapi_revisions r ON r.id = a.openapi_revision_id AND r.resource_id = o.resource_id
JOIN retrieval_coverage spec ON spec.extraction_id = a.id AND spec.diagnostic_key = 'specification'
  AND spec.outcome = 'extracted' AND spec.locator = '#'
CROSS JOIN LATERAL (
    SELECT count(*) AS n, count(DISTINCT p) AS distinct_n,
           jsonb_agg(p ORDER BY p) AS pairs
    FROM jsonb_array_elements(CASE WHEN jsonb_typeof(spec.detail->'viewer_operation_inventory') = 'array'
        THEN spec.detail->'viewer_operation_inventory' ELSE '[]'::jsonb END) p
) inventory
CROSS JOIN LATERAL (
    SELECT jsonb_agg(p ORDER BY p) AS pairs
    FROM (
        SELECT jsonb_build_array(u.metadata->>'method', u.metadata->>'path') AS p
        FROM retrieval_unit u
        WHERE u.extraction_id = a.id AND u.kind = 'openapi_operation' AND u.searchable
          AND EXISTS (SELECT FROM retrieval_chunk z WHERE z.unit_id = u.id AND z.extraction_id = a.id)
    ) rows
) units
CROSS JOIN LATERAL (
    SELECT jsonb_agg(p ORDER BY p) AS pairs
    FROM (
        SELECT jsonb_build_array(f.detail->>'method', f.detail->>'path') AS p
        FROM retrieval_coverage f
        WHERE f.extraction_id = a.id AND f.diagnostic_key = 'operation' AND f.outcome = 'extracted'
    ) rows
) operations
CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(g.validation_detail->'build'->'manifest'->'viewer_checks') = 'array'
    THEN g.validation_detail->'build'->'manifest'->'viewer_checks' ELSE '[]'::jsonb END
) v
WHERE g.validation_detail->'build'->'manifest'->>'assembly_policy' = 'snapshot-viewer-coverage-v2'
  AND g.validation_detail->'build'->'manifest'->'acquisition_id' = to_jsonb(g.acquisition_id)
  AND g.validation_detail->'build'->'manifest'->'version_id' = to_jsonb(g.version_id)
  AND (g.validation_detail->'build'->'manifest'->'viewer_associations') @>
      jsonb_build_array(jsonb_build_array(h.html_revision_id, a.openapi_revision_id))
  AND c.diagnostic_key = 'deferred-openapi-viewer' AND c.outcome = 'unsupported' AND c.substantive
  AND c.detail->'empty_shell' = 'true'::jsonb AND c.recovered_content IS NOT NULL
  AND v = jsonb_build_object(
      'html_revision_id', h.html_revision_id, 'observed_openapi', jsonb_build_array(a.openapi_revision_id),
      'complete_openapi', jsonb_build_array(a.openapi_revision_id), 'confirmed', true,
      'dispositions', jsonb_build_array(jsonb_build_object(
          'coverage_id', c.id, 'locator', c.locator, 'digest', c.evidence_digest, 'outcome', 'excluded'))
  )
  AND NOT EXISTS (
      SELECT FROM documentation_openapi_observations other
      WHERE other.acquisition_run_id = i.acquisition_run_id AND other.document_path = i.document_path
      AND (other.resource_id, other.revision_id) IS DISTINCT FROM (o.resource_id, o.revision_id)
  )
  AND NOT EXISTS (
      SELECT FROM retrieval_coverage f WHERE f.extraction_id = h.id AND f.id <> c.id
      AND (f.outcome = 'failed' OR (f.substantive AND f.outcome = 'unsupported'))
  )
  AND NOT EXISTS (
      SELECT FROM retrieval_coverage f WHERE f.extraction_id = a.id
      AND (f.outcome = 'failed' OR (f.substantive AND f.outcome = 'unsupported'))
  )
  AND inventory.n > 0 AND inventory.n = inventory.distinct_n
  AND spec.detail->'paths' = to_jsonb(r.path_count)
  AND r.path_count = (SELECT count(*) FROM retrieval_coverage p
                      WHERE p.extraction_id = a.id AND p.diagnostic_key = 'path' AND p.outcome = 'extracted')
  AND inventory.pairs = units.pairs AND inventory.pairs = operations.pairs;

CREATE OR REPLACE FUNCTION retrieval_guard_generation() RETURNS trigger LANGUAGE plpgsql AS $viewer_guard$
DECLARE
    viewer_evidence jsonb;
    declared_viewers integer;
    sealed_policy constant text := 'snapshot-viewer-coverage-v2';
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
        IF OLD.manifest_digest IS NOT NULL
           AND OLD.validation_detail->'build'->'manifest'->>'assembly_policy' = sealed_policy
           AND NEW.status <> 'validated' AND NEW IS DISTINCT FROM OLD THEN
            RAISE EXCEPTION 'Assembled viewer policy evidence is sealed' USING ERRCODE = '23514';
        END IF;

        IF NEW.status = 'validated' THEN
            IF OLD.validation_detail->'build'->'manifest'->>'assembly_policy' = sealed_policy THEN
                SELECT coalesce(jsonb_agg(evidence ORDER BY coverage_id), '[]'::jsonb)
                  INTO viewer_evidence FROM retrieval_verified_viewer_exclusion WHERE generation_id = OLD.id;
                SELECT count(*) INTO declared_viewers
                FROM jsonb_array_elements(OLD.validation_detail->'build'->'manifest'->'viewer_checks') v
                CROSS JOIN LATERAL jsonb_array_elements(v->'dispositions') d
                WHERE d->>'outcome' = 'excluded';

                IF OLD.manifest_digest IS NULL
                   OR OLD.validation_detail->'build'->>'digest' IS DISTINCT FROM OLD.manifest_digest
                   OR NEW.validation_detail->'build' IS DISTINCT FROM OLD.validation_detail->'build'
                   OR NEW.validation_detail->'viewer_exclusions' IS DISTINCT FROM viewer_evidence
                   OR declared_viewers <> jsonb_array_length(viewer_evidence)
                   OR OLD.validation_detail->'build'->'manifest'->'members' IS DISTINCT FROM (
                       SELECT jsonb_agg(jsonb_build_array(s.kind, s.revision_id, e.id, e.output_digest)
                                        ORDER BY s.kind, s.revision_id)
                       FROM retrieval_generation_coverage s JOIN retrieval_extraction e ON e.id = s.extraction_id
                       WHERE s.generation_id = OLD.id AND s.included
                   )
                THEN
                    RAISE EXCEPTION 'Generation viewer or build evidence does not match the pinned snapshot'
                        USING ERRCODE = '23514';
                END IF;
            ELSIF coalesce(NEW.validation_detail->'viewer_exclusions', '[]'::jsonb) <> '[]'::jsonb
                  OR NEW.validation_detail->'build'->'manifest'->>'assembly_policy' = sealed_policy THEN
                RAISE EXCEPTION 'Viewer exclusions require the sealed assembly policy' USING ERRCODE = '23514';
            END IF;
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
                AND NOT EXISTS (SELECT FROM retrieval_verified_viewer_exclusion v
                    WHERE v.generation_id = NEW.id AND v.coverage_id = c.id)
            )
        ) THEN
            RAISE EXCEPTION 'Generation coverage is incomplete or unapproved' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END $viewer_guard$;

COMMIT;
