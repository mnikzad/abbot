-- Stage 1: raw job-alert links as they arrive from intake workflows (e.g. Gmail).

CREATE TABLE IF NOT EXISTS ingested_links (
    -- Stable ID assigned at ingest; joins all downstream pipeline tables.
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source TEXT NOT NULL,
    -- Caller-defined dedup key within source (e.g. gmail:messageId:0).
    source_id TEXT,
    raw_url TEXT NOT NULL,
    -- Source-specific intake fields (e.g. LinkedIn job-alert title, company, location).
    source_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status ingested_link_status NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ingested_links_status ON ingested_links (status);
CREATE INDEX IF NOT EXISTS idx_ingested_links_source_ingested_at ON ingested_links (source, ingested_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_ingested_links_source_raw_url ON ingested_links (source, raw_url);
CREATE UNIQUE INDEX IF NOT EXISTS idx_ingested_links_source_source_id
    ON ingested_links (source, source_id)
    WHERE source_id IS NOT NULL;

COMMENT ON TABLE ingested_links IS
    'Canonical registry of job post URLs discovered during intake; id is the pipeline join key.';
COMMENT ON COLUMN ingested_links.source_id IS
    'Caller-defined dedup key within source (e.g. gmail:messageId:0).';
COMMENT ON COLUMN ingested_links.source_metadata IS
    'Source-specific intake metadata (JSON). Gmail/LinkedIn alerts: title, company, location, salary_hint, email context.';