-- Shared types for the job pipeline write model (Postgres, separate from n8n SQLite).
-- ENUM types: no CREATE TYPE IF NOT EXISTS for AS ENUM — use duplicate_object guard.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

DO $$
BEGIN
    CREATE TYPE ingested_link_status AS ENUM (
        'pending',
        'accepted',
        'rejected',
        'failed'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    CREATE TYPE job_ad_status AS ENUM (
        'pending',
        'extracted',
        'needs_review',
        'failed',
        'archived'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    CREATE TYPE assessment_status AS ENUM (
        'pending',
        'scored',
        'shortlisted',
        'rejected',
        'failed'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    CREATE TYPE application_status AS ENUM (
        'draft',
        'pending_approval',
        'approved',
        'submitted',
        'recorded',
        'withdrawn',
        'failed'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;