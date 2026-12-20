-- Move hardcoded filter.job_post title rejection rules into assessment_profiles.rules.knockout_rules
-- so filter.job_post and assess.job_post share a single deterministic rule source.
-- Idempotent: only appends each rule when its id is absent from the active default profile.

WITH rule_additions AS (
    SELECT jsonb_build_array(
        jsonb_build_object(
            'id', 'hard_reject_stack',
            'label', 'Excluded title stacks',
            'guidance', 'Reject postings whose title explicitly targets excluded stacks (e.g., C#, .NET).',
            'enabled', true,
            'matchers', jsonb_build_object(
                'blocked_title_patterns', jsonb_build_array('\bc\s*#', '\.net\b', '\bcsharp\b')
            )
        ),
        jsonb_build_object(
            'id', 'non_latin_title',
            'label', 'Non-Latin characters in title',
            'guidance', 'Reject postings whose title contains characters outside the allowed Latin and punctuation set.',
            'enabled', true,
            'matchers', jsonb_build_object(
                'blocked_title_patterns', jsonb_build_array('[^\u0000-\u024F\s·|.,''’()\-]')
            )
        )
    ) AS new_rules
),
missing AS (
    SELECT
        p.id,
        COALESCE(
            (
                SELECT jsonb_agg(nr)
                FROM jsonb_array_elements(ra.new_rules) AS nr
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM jsonb_array_elements(COALESCE(p.rules->'knockout_rules', '[]'::jsonb)) AS er
                    WHERE er->>'id' = nr->>'id'
                )
            ),
            '[]'::jsonb
        ) AS to_add
    FROM assessment_profiles p
    CROSS JOIN rule_additions ra
    WHERE p.name = 'default'
)
UPDATE assessment_profiles p
SET
    rules = jsonb_set(
        p.rules,
        '{knockout_rules}',
        COALESCE(p.rules->'knockout_rules', '[]'::jsonb) || m.to_add
    ),
    version = p.version + 1,
    updated_at = now()
FROM missing m
WHERE p.id = m.id
  AND jsonb_array_length(m.to_add) > 0;
