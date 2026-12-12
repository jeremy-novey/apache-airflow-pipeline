-- Select current publications and their evidence in one statement snapshot.
WITH exact AS MATERIALIZED (
    SELECT unit_id, bool_or(attribution = 'local') AS is_local
    FROM retrieval_identifier
    WHERE md5(value) = md5(%(query)s) AND value = %(query)s
    GROUP BY unit_id
), candidates AS (
    SELECT id FROM retrieval_chunk
    WHERE to_tsvector('english', indexed_text) @@ plainto_tsquery('english', %(query)s)
    UNION
    SELECT c.id FROM exact x JOIN retrieval_chunk c ON c.unit_id = x.unit_id
), scored AS (
    SELECT p.version, p.generation_id, p.acquisition_id, u.id AS unit_id,
           c.id AS chunk_id, u.kind AS source_type, c.indexed_text AS passage,
           CASE WHEN x.unit_id IS NULL THEN 'full_text' ELSE 'exact_identifier' END AS match_type,
           -- Separate score bands for local identifiers, other identifiers and text.
           (CASE WHEN x.is_local THEN 7 WHEN x.unit_id IS NOT NULL THEN 4 ELSE 0 END
            + CASE WHEN x.unit_id IS NOT NULL AND strpos(c.indexed_text, %(query)s) > 0 THEN 1 ELSE 0 END
            + CASE WHEN to_tsvector('english', evidence.body) @@ q.terms THEN 1 ELSE 0 END
            + ts_rank_cd(to_tsvector('english', c.indexed_text), q.terms, 32)) AS score
    FROM candidates h
    JOIN retrieval_chunk c ON c.id = h.id
    JOIN retrieval_unit u ON u.id = c.unit_id AND u.searchable
    JOIN retrieval_generation_member m ON m.extraction_id = c.extraction_id
    JOIN retrieval_current_publication p ON p.generation_id = m.generation_id
    LEFT JOIN exact x ON x.unit_id = u.id
    CROSS JOIN (SELECT plainto_tsquery('english', %(query)s) AS terms) q
    CROSS JOIN LATERAL (
        SELECT string_agg(substr(b.local_text, s.start_char + 1, s.end_char - s.start_char),
                          ' ' ORDER BY s.ordinal) AS body
        FROM retrieval_chunk_slice s JOIN retrieval_block b ON b.id = s.block_id
        WHERE s.chunk_id = c.id AND s.attribution = 'local'
    ) evidence
    WHERE p.package = %(package)s
      AND (%(version)s IS NULL OR p.version = %(version)s)
      AND (%(source_type)s IS NULL OR u.kind = %(source_type)s)
), best AS (
    SELECT DISTINCT ON (generation_id, unit_id) *
    FROM scored
    ORDER BY generation_id, unit_id, score DESC, chunk_id
), hits AS (
    SELECT * FROM best ORDER BY score DESC, generation_id DESC, unit_id LIMIT %(limit)s
)
SELECT h.*, doc.title AS document_title, parent.title AS parent_section,
       u.title AS section, coalesce(r.url, doc.observed_url) AS source_url,
       CASE WHEN e.html_revision_id IS NOT NULL THEN u.anchor END AS anchor
FROM hits h
JOIN retrieval_unit u ON u.id = h.unit_id
LEFT JOIN retrieval_unit parent ON parent.id = u.parent_id
JOIN retrieval_extraction e ON e.id = u.extraction_id
LEFT JOIN documentation_openapi_revisions o ON o.id = e.openapi_revision_id
LEFT JOIN documentation_openapi_resources r ON r.id = o.resource_id
LEFT JOIN LATERAL (
    SELECT d.title, i.observed_url
    FROM documentation_acquisition_items i
    JOIN documentation_documents d ON d.id = i.document_id
    WHERE i.acquisition_run_id = h.acquisition_id
      AND (i.revision_id = e.html_revision_id OR EXISTS (
          SELECT FROM documentation_openapi_observations obs
          WHERE obs.acquisition_run_id = h.acquisition_id
            AND obs.revision_id = o.id AND obs.document_path = i.document_path
      ))
    ORDER BY i.document_path COLLATE "C" LIMIT 1
) doc ON true
ORDER BY h.score DESC, h.generation_id DESC, h.unit_id
