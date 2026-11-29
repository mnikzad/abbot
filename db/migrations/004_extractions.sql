-- Optional history of extraction passes (re-runs, parser versions) per job ad.

CREATE TABLE IF NOT EXISTS extractions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_ad_id UUID NOT NULL REFERENCES job_ads (id) ON DELETE CASCADE,
    -- Snapshot of fields produced by a single extraction run.
    title TEXT,
    company TEXT,
    location TEXT,
    url TEXT,
    description TEXT,
    fields JSONB NOT NULL DEFAULT '{}'::jsonb,
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_extractions_job_ad_id ON extractions (job_ad_id, extracted_at DESC);

COMMENT ON TABLE extractions IS
    'Append-only extraction attempts linked to job_ads; fields captures parser output metadata.';