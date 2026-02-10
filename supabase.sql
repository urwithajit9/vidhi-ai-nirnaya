-- 1. Enable the pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. Create the unified knowledge table
CREATE TABLE knowledge_base (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  content text,
  metadata jsonb,
  embedding vector(384) -- Dimension for MiniLM
);

-- 3. Create a search function for Nirnaya UI later
CREATE OR REPLACE FUNCTION match_documents (
  query_embedding vector(384),
  match_threshold float,
  match_count int
)
RETURNS TABLE (
  id uuid,
  content text,
  metadata jsonb,
  similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
  RETURN QUERY
  SELECT
    knowledge_base.id,
    knowledge_base.content,
    knowledge_base.metadata,
    1 - (knowledge_base.embedding <=> query_embedding) AS similarity
  FROM knowledge_base
  WHERE 1 - (knowledge_base.embedding <=> query_embedding) > match_threshold
  ORDER BY similarity DESC
  LIMIT match_count;
END;
$$;


-- 1. Add new structural columns to existing table
ALTER TABLE knowledge_base
ADD COLUMN IF NOT EXISTS doc_level text DEFAULT 'p1', -- p0=Law, p1=Notice, p2=Circular
ADD COLUMN IF NOT EXISTS parent_id uuid REFERENCES knowledge_base(id),
ADD COLUMN IF NOT EXISTS effective_date date;

-- 2. Update your existing 10 circulars to 'p2' (Circulars)
UPDATE knowledge_base SET doc_level = 'p2' WHERE metadata->>'type' = 'circular';

CREATE TABLE itc_hs_master (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hs_code varchar(10) NOT NULL,       -- 4, 6, or 8 digit code
    description text,                   -- Product name
    import_policy text,                 -- Free / Restricted / Prohibited
    policy_conditions text,             -- The "fine print"
    schedule_type text CHECK (schedule_type IN ('import', 'export')),
    chapter_num int,
    metadata jsonb DEFAULT '{}'
);

-- Index for instant 8-digit lookups
CREATE INDEX idx_hs_code ON itc_hs_master (hs_code);


# updated TABLE
-- ========================================
-- ITC(HS) Master Table - Improved Schema
-- ========================================

-- Drop existing table if you want to recreate (CAUTION: This deletes data)
-- DROP TABLE IF EXISTS itc_hs_master CASCADE;

-- Create improved table structure
CREATE TABLE IF NOT EXISTS itc_hs_master (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hs_code varchar(10) NOT NULL,           -- 4, 6, or 8 digit HS code
    description text,                        -- Product description
    import_policy text,                      -- Policy: Free/Restricted/Prohibited
    policy_conditions text,                  -- Detailed conditions/requirements
    schedule_type text NOT NULL              -- 'import' or 'export'
        CHECK (schedule_type IN ('import', 'export')),
    chapter_num int,                         -- Chapter number (first 2 digits)
    metadata jsonb DEFAULT '{}',             -- Additional metadata
    created_at timestamp DEFAULT now(),
    updated_at timestamp DEFAULT now(),

    -- Unique constraint: same HS code can exist for both import and export
    CONSTRAINT unique_hs_schedule UNIQUE (hs_code, schedule_type)
);

-- ========================================
-- Indexes for Performance
-- ========================================

-- Primary lookup index
CREATE INDEX IF NOT EXISTS idx_hs_code ON itc_hs_master (hs_code);

-- Filter by schedule type
CREATE INDEX IF NOT EXISTS idx_schedule_type ON itc_hs_master (schedule_type);

-- Filter by chapter
CREATE INDEX IF NOT EXISTS idx_chapter ON itc_hs_master (chapter_num);

-- Combined index for common queries
CREATE INDEX IF NOT EXISTS idx_hs_schedule ON itc_hs_master (hs_code, schedule_type);

-- Policy search
CREATE INDEX IF NOT EXISTS idx_policy ON itc_hs_master (import_policy);

-- Full text search on descriptions (useful for product searches)
CREATE INDEX IF NOT EXISTS idx_description_fts ON itc_hs_master
    USING gin(to_tsvector('english', description));

-- ========================================
-- Helper Functions
-- ========================================

-- Function to update the updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Trigger to auto-update timestamp
DROP TRIGGER IF EXISTS update_itc_hs_master_updated_at ON itc_hs_master;
CREATE TRIGGER update_itc_hs_master_updated_at
    BEFORE UPDATE ON itc_hs_master
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ========================================
-- Useful Views
-- ========================================

-- View for export policies only
CREATE OR REPLACE VIEW export_policies AS
SELECT
    hs_code,
    description,
    import_policy as export_policy,
    policy_conditions,
    chapter_num,
    metadata
FROM itc_hs_master
WHERE schedule_type = 'export';

-- View for import policies only
CREATE OR REPLACE VIEW import_policies AS
SELECT
    hs_code,
    description,
    import_policy,
    policy_conditions,
    chapter_num,
    metadata
FROM itc_hs_master
WHERE schedule_type = 'import';

-- ========================================
-- Sample Queries
-- ========================================

-- Get all export policies for a specific chapter
-- SELECT * FROM itc_hs_master
-- WHERE schedule_type = 'export' AND chapter_num = 1
-- ORDER BY hs_code;

-- Search for products by keyword
-- SELECT hs_code, description, import_policy
-- FROM itc_hs_master
-- WHERE schedule_type = 'export'
--   AND to_tsvector('english', description) @@ to_tsquery('english', 'horse')
-- ORDER BY hs_code;

-- Get policy for specific HS code
-- SELECT * FROM itc_hs_master
-- WHERE hs_code = '01012100' AND schedule_type = 'export';

-- Count policies by type
-- SELECT
--     schedule_type,
--     import_policy,
--     COUNT(*) as count
-- FROM itc_hs_master
-- GROUP BY schedule_type, import_policy
-- ORDER BY schedule_type, import_policy;