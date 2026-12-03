-- Canonical job data. Lifecycle state is recorded in job_events.
CREATE TABLE IF NOT EXISTS jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    raw_url TEXT NOT NULL,
    source TEXT NOT NULL,
    source_id TEXT,
    title TEXT,
    company TEXT,
    description TEXT,
    raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_source_raw_url
    ON jobs (source, raw_url);
CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_source_source_id
    ON jobs (source, source_id)
    WHERE source_id IS NOT NULL;

COMMENT ON TABLE jobs IS 'Canonical job data; lifecycle lives in job_events.';
