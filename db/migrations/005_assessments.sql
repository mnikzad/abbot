-- Scoring / ranking passes after structured job data exists.

CREATE TABLE IF NOT EXISTS assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_ad_id UUID NOT NULL REFERENCES job_ads (id) ON DELETE CASCADE,
    score NUMERIC(6, 2),
    rank INTEGER,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    assessed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status assessment_status NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_assessments_job_ad_id ON assessments (job_ad_id, assessed_at DESC);
CREATE INDEX IF NOT EXISTS idx_assessments_status_score ON assessments (status, score DESC NULLS LAST);

COMMENT ON TABLE assessments IS
    'Heuristic or model-based evaluation of a job_ad; details holds rubric notes and features.';