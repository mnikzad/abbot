-- Allow en-dash (U+2013) and em-dash (U+2014) in non_latin_title matcher so
-- valid English/European job titles are not falsely rejected.
-- Idempotent: only updates rules whose pattern still matches the old expression.

UPDATE assessment_profiles p
SET
    rules = jsonb_set(
        p.rules,
        '{knockout_rules}',
        (
            SELECT jsonb_agg(
                CASE
                    WHEN r->>'id' = 'non_latin_title'
                     AND r->'matchers'->'blocked_title_patterns' = jsonb_build_array('[^\u0000-\u024F\s·|.,''’()\-]')
                    THEN jsonb_set(
                        r,
                        '{matchers,blocked_title_patterns}',
                        jsonb_build_array('[^\u0000-\u024F\s·|.,''’()\-\u2013\u2014]')
                    )
                    ELSE r
                END
            )
            FROM jsonb_array_elements(COALESCE(p.rules->'knockout_rules', '[]'::jsonb)) AS r
        )
    ),
    version = p.version + 1,
    updated_at = now()
WHERE p.name = 'default'
  AND EXISTS (
      SELECT 1
      FROM jsonb_array_elements(COALESCE(p.rules->'knockout_rules', '[]'::jsonb)) AS r
      WHERE r->>'id' = 'non_latin_title'
        AND r->'matchers'->'blocked_title_patterns' = jsonb_build_array('[^\u0000-\u024F\s·|.,''’()\-]')
  );
