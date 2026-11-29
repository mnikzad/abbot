-- Application prep and submission tracking for jobs that cleared assessment.

CREATE TABLE IF NOT EXISTS applications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_ad_id UUID NOT NULL REFERENCES job_ads (id) ON DELETE CASCADE,
    form_prefill JSONB NOT NULL DEFAULT '{}'::jsonb,
    approval_status application_status NOT NULL DEFAULT 'draft',
    submitted_at TIMESTAMPTZ,
    -- What was actually sent or logged on the employer site after submit.
    submission_details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_applications_job_ad_id ON applications (job_ad_id);
CREATE INDEX IF NOT EXISTS idx_applications_approval_status ON applications (approval_status);

COMMENT ON TABLE applications IS
    'Human-in-the-loop apply flow: pre-filled forms, approval gates, and submission audit trail.';