-- Board read model. Application workflow projects this snapshot from job_events.
CREATE TABLE IF NOT EXISTS job_current_state (
    job_id UUID PRIMARY KEY REFERENCES jobs (id) ON DELETE CASCADE,
    filter_status TEXT,
    extract_status TEXT,
    assess_status TEXT,
    apply_status TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_job_current_state_filter
    ON job_current_state (filter_status);
CREATE INDEX IF NOT EXISTS idx_job_current_state_extract
    ON job_current_state (extract_status);
CREATE INDEX IF NOT EXISTS idx_job_current_state_assess
    ON job_current_state (assess_status);
CREATE INDEX IF NOT EXISTS idx_job_current_state_apply
    ON job_current_state (apply_status);

COMMENT ON TABLE job_current_state IS 'Board read model projected from job_events by the application.';
