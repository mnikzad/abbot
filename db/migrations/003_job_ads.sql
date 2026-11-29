-- Stage 2: one job listing per ingested link (same id for a straight-through key).

CREATE TABLE IF NOT EXISTS job_ads (
    -- Reuse ingest id so job_ad_id is stable from first sighting of the URL.
    id UUID PRIMARY KEY REFERENCES ingested_links (id) ON DELETE CASCADE,
    title TEXT,
    company TEXT,
    location TEXT,
    url TEXT,
    description TEXT,
    -- Overflow / vendor-specific fields (salary snippets, skills, etc.).
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    extracted_at TIMESTAMPTZ,
    status job_ad_status NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_job_ads_status ON job_ads (status);
CREATE INDEX IF NOT EXISTS idx_job_ads_extracted_at ON job_ads (extracted_at DESC NULLS LAST);
CREATE INDEX IF NOT EXISTS idx_job_ads_details ON job_ads USING gin (details);

COMMENT ON TABLE job_ads IS
    'Normalized job posting record keyed by ingested_links.id; populated by extract stages.';