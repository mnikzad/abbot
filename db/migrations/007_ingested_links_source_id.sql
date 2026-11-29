-- Backfill for databases created before source_id lived in 002_ingested_links.sql.
-- Safe to re-run; safe to remove from the repo once every environment has applied it.

ALTER TABLE ingested_links
    ADD COLUMN IF NOT EXISTS source_id TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS idx_ingested_links_source_source_id
    ON ingested_links (source, source_id)
    WHERE source_id IS NOT NULL;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'ingested_links'
          AND column_name = 'source_id'
    ) THEN
        COMMENT ON COLUMN ingested_links.source_id IS
            'Caller-defined dedup key within source (e.g. gmail:messageId:0).';
    END IF;
END $$;