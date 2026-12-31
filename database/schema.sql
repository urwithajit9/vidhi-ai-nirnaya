-- Complete schema for a new database. It never drops or changes existing tables.
CREATE EXTENSION IF NOT EXISTS vector;

-- Passages from laws, notifications, circulars and public notices.
-- metadata: title, number, date, doc_type, file, page
CREATE TABLE IF NOT EXISTS knowledge_base (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    content text NOT NULL,
    metadata jsonb NOT NULL DEFAULT '{}',
    embedding vector(384),                  -- all-MiniLM-L6-v2
    doc_level text NOT NULL DEFAULT 'p1',   -- p0 law, p1 notification, p2 circular, p2_pn public notice
    parent_id uuid REFERENCES knowledge_base(id),
    effective_date date
);
CREATE INDEX IF NOT EXISTS idx_kb_embedding ON knowledge_base USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_kb_words ON knowledge_base USING gin (to_tsvector('english', content));
CREATE INDEX IF NOT EXISTS idx_kb_file ON knowledge_base ((metadata->>'file'));

-- ITC(HS) import and export schedules.
-- metadata: path (wording of the parent headings), page, notification, notification_date
CREATE TABLE IF NOT EXISTS itc_hs_master (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hs_code varchar(10) NOT NULL,
    description text,
    policy text,
    policy_conditions text,
    schedule_type text NOT NULL CHECK (schedule_type IN ('import', 'export')),
    chapter_num int,
    hs_level int,                           -- number of digits: 2, 4, 6 or 8
    parent_hs_code varchar(10),
    metadata jsonb NOT NULL DEFAULT '{}',
    embedding vector(384),
    created_at timestamp DEFAULT now(),
    updated_at timestamp DEFAULT now(),
    CONSTRAINT unique_hs_schedule UNIQUE (hs_code, schedule_type)
);
CREATE INDEX IF NOT EXISTS idx_hs_chapter ON itc_hs_master (chapter_num, schedule_type);
-- These match the backend's HS search. One vector index per schedule, because a shared
-- index can return too few rows after filtering.
CREATE INDEX IF NOT EXISTS idx_hs_import_embedding ON itc_hs_master
    USING hnsw (embedding vector_cosine_ops) WHERE schedule_type = 'import' AND hs_level = 8;
CREATE INDEX IF NOT EXISTS idx_hs_export_embedding ON itc_hs_master
    USING hnsw (embedding vector_cosine_ops) WHERE schedule_type = 'export' AND hs_level = 8;
CREATE INDEX IF NOT EXISTS idx_hs_path_words ON itc_hs_master
    USING gin (to_tsvector('english', metadata->>'path'));

-- Supabase lets its public "anon" role read tables without row level security. The owner is not limited by it.
ALTER TABLE knowledge_base ENABLE ROW LEVEL SECURITY;
ALTER TABLE itc_hs_master ENABLE ROW LEVEL SECURITY;
