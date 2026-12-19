-- Versioned candidate profile, malleable knockout rules, weighted criteria, and thresholds.
CREATE TABLE IF NOT EXISTS assessment_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT false,
    version INT NOT NULL DEFAULT 1,
    profile JSONB NOT NULL DEFAULT '{}'::jsonb,
    rules JSONB NOT NULL DEFAULT '{}'::jsonb,
    thresholds JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_assessment_profiles_single_active
    ON assessment_profiles (is_active)
    WHERE is_active = true;

COMMENT ON TABLE assessment_profiles IS 'Versioned candidate profile, knockout rules, weighted criteria, and tier thresholds.';

INSERT INTO assessment_profiles (name, is_active, version, profile, rules, thresholds)
VALUES (
    'default',
    true,
    1,
    '{
      "summary": "Starter candidate profile template. Replace with your engineering background, experience, and preferences before live calibration.",
      "target_roles": ["Software Engineer", "Backend Engineer", "Platform Engineer"],
      "core_stack": ["Python", "TypeScript", "PostgreSQL", "Docker"],
      "languages": ["English"],
      "location_preferences": ["Remote", "EU", "Relocation / Visa sponsorship"],
      "work_authorization": "Specify citizenship, current location, and visa/sponsorship requirements here.",
      "notes": "Customize this active row in assessment_profiles before running live job assessment."
    }'::jsonb,
    '{
      "knockout_rules": [
        {
          "id": "blocked_company_or_keyword",
          "label": "Blocked companies or hard-exclude keywords",
          "guidance": "Reject postings from explicitly blocked companies or containing hard-exclude keywords.",
          "enabled": false,
          "matchers": {
            "blocked_companies": [],
            "blocked_keywords": []
          }
        },
        {
          "id": "hard_reject_stack",
          "label": "Excluded title stacks",
          "guidance": "Reject postings whose title explicitly targets excluded stacks (e.g., C#, .NET).",
          "enabled": true,
          "matchers": {
            "blocked_title_patterns": ["\\bc\\s*#", "\\.net\\b", "\\bcsharp\\b"]
          }
        },
        {
          "id": "non_latin_title",
          "label": "Non-Latin characters in title",
          "guidance": "Reject postings whose title contains characters outside the allowed Latin and punctuation set.",
          "enabled": true,
          "matchers": {
            "blocked_title_patterns": ["[^\\u0000-\\u024F\\s·|.,'’()\\-\\u2013\\u2014]"]
          }
        },
        {
          "id": "work_authorization",
          "label": "Work authorization & location eligibility",
          "guidance": "Fail only when the posting explicitly requires citizenship, security clearance, or local work authorization incompatible with the candidate profile, or strictly requires incompatible onsite attendance.",
          "enabled": true,
          "matchers": {}
        },
        {
          "id": "language_requirement",
          "label": "Required spoken/written language",
          "guidance": "Fail if the role explicitly mandates fluency in a spoken/written language not listed in the candidate profile languages.",
          "enabled": true,
          "matchers": {}
        }
      ],
      "criteria": [
        {
          "id": "role_alignment",
          "label": "Role & seniority alignment",
          "guidance": "How closely the title, scope, and seniority match the candidate target_roles and background summary.",
          "weight": 0.35,
          "enabled": true
        },
        {
          "id": "tech_stack_fit",
          "label": "Technical stack & domain fit",
          "guidance": "Overlap between required/preferred technologies and the candidate core_stack and engineering background.",
          "weight": 0.35,
          "enabled": true
        },
        {
          "id": "location_and_setup",
          "label": "Location, remote & relocation fit",
          "guidance": "Alignment with the candidate location_preferences (remote, hybrid, relocation or visa sponsorship support).",
          "weight": 0.20,
          "enabled": true
        },
        {
          "id": "role_clarity_and_growth",
          "label": "Role clarity & engineering growth",
          "guidance": "Clarity of responsibilities, engineering scope, and growth potential stated in the posting.",
          "weight": 0.10,
          "enabled": true
        }
      ]
    }'::jsonb,
    '{
      "shortlisted_min_score": 75,
      "maybe_min_score": 50
    }'::jsonb
)
ON CONFLICT DO NOTHING;
