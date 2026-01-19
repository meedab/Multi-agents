-- 1. Enable Full-Text Search and Vector extensions
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. Documents Catalog to track ingested files
CREATE TABLE IF NOT EXISTS documents_catalog (
    id BIGSERIAL PRIMARY KEY,
    filename TEXT NOT NULL,
    company_name TEXT NOT NULL,
    fiscal_year TEXT NOT NULL,
    total_pages INT,
    total_chunks INT,
    progress INT DEFAULT 0,
    status TEXT DEFAULT 'ingested',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(company_name, fiscal_year, filename)
);

-- 3. Core Documents table (Updated for Hybrid Search)
CREATE TABLE IF NOT EXISTS financial_documents (
    id BIGSERIAL PRIMARY KEY,
    document_id BIGINT REFERENCES documents_catalog(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    metadata JSONB NOT NULL,
    embedding VECTOR(1536) NOT NULL,
    fts tsvector GENERATED ALWAYS AS (to_tsvector('french', content)) STORED,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 4. Assets table
CREATE TABLE IF NOT EXISTS document_assets (
    id BIGSERIAL PRIMARY KEY,
    document_id BIGINT REFERENCES documents_catalog(id) ON DELETE CASCADE,
    company_name TEXT,
    fiscal_year TEXT,
    page INT,
    asset_type TEXT, 
    image_url TEXT,
    extracted_text TEXT,
    confidence FLOAT,
    embedding VECTOR(1536), -- Added for semantic image retrieval
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 5. Standard Vector Search (Fallback)
CREATE OR REPLACE FUNCTION match_financial_documents (
  query_embedding VECTOR(1536),
  match_threshold FLOAT,
  match_count INT,
  filter_metadata JSONB DEFAULT '{}'::JSONB
)
RETURNS TABLE (
  id BIGINT,
  content TEXT,
  metadata JSONB,
  similarity FLOAT
)
LANGUAGE plpgsql
AS $$
BEGIN
  RETURN QUERY
  SELECT
    fd.id,
    fd.content,
    fd.metadata,
    1 - (fd.embedding <=> query_embedding) AS similarity
  FROM financial_documents fd
  WHERE (1 - (fd.embedding <=> query_embedding) > match_threshold)
    AND (filter_metadata = '{}'::JSONB OR fd.metadata @> filter_metadata)
  ORDER BY fd.embedding <=> query_embedding
  LIMIT match_count;
END;
$$;

-- 6. HYBRID SEARCH FUNCTION
-- Combines Semantic (Vector) and Keyword (FTS) scores
CREATE OR REPLACE FUNCTION hybrid_match_financial_documents(
    query_text TEXT,
    query_embedding VECTOR(1536),
    match_count INT DEFAULT 5,
    filter_metadata JSONB DEFAULT '{}'::JSONB,
    full_text_weight FLOAT DEFAULT 1.0,
    vector_weight FLOAT DEFAULT 1.0
)
RETURNS TABLE (
    id BIGINT,
    content TEXT,
    metadata JSONB,
    similarity FLOAT,
    rank_score FLOAT
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    WITH semantic_search AS (
        SELECT 
            fd.id,
            1 - (fd.embedding <=> query_embedding) AS score
        FROM financial_documents fd
        WHERE (filter_metadata = '{}'::JSONB OR fd.metadata @> filter_metadata)
        ORDER BY fd.embedding <=> query_embedding
        LIMIT match_count * 2
    ),
    keyword_search AS (
        SELECT 
            fd.id,
            ts_rank_cd(fd.fts, websearch_to_tsquery('french', query_text)) AS score
        FROM financial_documents fd
        WHERE (filter_metadata = '{}'::JSONB OR fd.metadata @> filter_metadata)
          AND fd.fts @@ websearch_to_tsquery('french', query_text)
        ORDER BY score DESC
        LIMIT match_count * 2
    )
    SELECT
        fd.id,
        fd.content,
        fd.metadata,
        COALESCE(ss.score, 0)::FLOAT AS similarity,
        (
            vector_weight * COALESCE(ss.score, 0) + 
            full_text_weight * COALESCE(ks.score, 0)
        ) AS rank_score
    FROM financial_documents fd
    LEFT JOIN semantic_search ss ON fd.id = ss.id
    LEFT JOIN keyword_search ks ON fd.id = ks.id
    WHERE ss.id IS NOT NULL OR ks.id IS NOT NULL
    ORDER BY rank_score DESC
    LIMIT match_count;
END;
$$;
