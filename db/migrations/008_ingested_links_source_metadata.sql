-- Backfill for databases created before source_metadata lived in 002_ingested_links.sql.
-- Safe to re-run; safe to remove from the repo once every environment has applied it.

ALTER TABLE ingested_links
    ADD COLUMN IF NOT EXISTS source_metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'ingested_links'
          AND column_name = 'source_metadata'
    ) THEN
        COMMENT ON COLUMN ingested_links.source_metadata IS
            'Source-specific intake metadata (JSON). Gmail/LinkedIn alerts: title, company, location, salary_hint, email context.';
    END IF;
END $$;