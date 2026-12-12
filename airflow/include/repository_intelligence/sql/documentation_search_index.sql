-- Run outside a transaction so generation writers can continue.
CREATE INDEX CONCURRENTLY IF NOT EXISTS retrieval_chunk_english_gin
    ON retrieval_chunk USING gin (to_tsvector('english', indexed_text));
