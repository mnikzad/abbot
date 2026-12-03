-- Append-only business events for the job pipeline.
CREATE TABLE IF NOT EXISTS job_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID NOT NULL REFERENCES jobs (id) ON DELETE CASCADE,
    stage TEXT NOT NULL CHECK (stage IN ('filter', 'extract', 'assess', 'apply')),
    event_type TEXT NOT NULL,
    status TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_job_events_job_created
    ON job_events (job_id, created_at);
CREATE INDEX IF NOT EXISTS idx_job_events_job_stage_created
    ON job_events (job_id, stage, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_job_events_created
    ON job_events (created_at);

COMMENT ON TABLE job_events IS 'Append-only stage decisions (filter, extract, assess, apply).';
