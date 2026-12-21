# Job Filtering & Assessment Design

> Overview of how Abbot currently filters, evaluates, and triages job postings, plus which design decisions are intentionally deferred.
> For domain terminology, see [`GLOSSARY.md`](../GLOSSARY.md). For orchestration and persistence ADRs, see [ADR-0003](./adr/0003-n8n-native-assessment-workflow.md) and [ADR-0004](./adr/0004-store-repository-service.md).

## End-to-End Flow

Abbot runs two deterministic gates and one structured LLM evaluation across two n8n workflows backed by versioned Postgres config (`assessment_profiles`, served via `GET http://store:8788/assessment-profiles/active`):

```mermaid
flowchart LR
  Intake["intake.* (pending)"] --> Filter["filter.job_post<br/>deterministic matchers + URL dedupe"]
  Filter -->|passed| Extract["extract.job_post<br/>Playwright full description"]
  Filter -->|rejected / duplicate| Stop1["Stop (no scrape)"]
  Extract -->|extracted| Gate["assess.job_post:<br/>deterministic knockout gate"]
  Gate -->|hit| Skip["skipped (score: 0,<br/>method: deterministic_gate)"]
  Gate -->|pass| LLM["Evaluate job with LLM<br/>(rubric + structured output)"]
  LLM -->|ok| Score["Aggregate assessment score<br/>(weighted mean + confidence)"]
  Score --> Triage["Classify triage tier<br/>(apply thresholds)"]
  Triage --> Commit["Commit assess event<br/>(shortlisted | maybe | skipped)"]
```

1. **Pre-extraction filter ([`filter.job_post.json`](../n8n/workflows/filter.job_post.json)):**
   - Runs before scraping on cheap metadata (`title`, `company`, `location`, `url`, `source_metadata`).
   - Loads the active `assessment_profiles` row once per batch and checks enabled **Knockout Rules** that carry deterministic `matchers`.
   - Rejects obvious mismatches early (`filter_status = rejected`) and marks in-batch URL duplicates (`filter_status = duplicate`).
2. **Pre-LLM knockout gate ([`assess.job_post.json`](../n8n/workflows/assess.job_post.json)):**
   - Runs after `extract.job_post` fills in the full description and page title (catching jobs that bypassed metadata filtering via `needs_page` or predated a rule change).
   - Evaluates the exact same `matchers` contract against full posting data. On a hit, it skips the LLM call and writes `recommended_status = skipped`, `score = 0`, `confidence = high`, `method = deterministic_gate`.
3. **LLM rubric evaluation (`Evaluate job with LLM`):**
   - Uses Gemini (`Google Gemini Chat Model`) with `Structured Output Parser` to evaluate every enabled **Knockout Rule** (`met` | `unmet` | `unknown` + evidence) and **Weighted Criterion** (`met` | `partial` | `unmet` | `unknown`, score `0–100` or `null`, + evidence), plus `highlights`, `red_flags`, and `open_questions`.
   - On LLM errors (`onError: continueRegularOutput`), no `assess` event is committed so the job stays retryable.
4. **Weighted scoring (`Aggregate assessment score`):**
   - Pure deterministic math over *known* (non-`null`) criterion scores. Computes `score`, `known_weight_ratio`, and `confidence` (`low` | `medium` | `high`), and folds unmet/unknown constraints into `red_flags` / `open_questions`.
5. **Triage policy (`Classify triage tier`):**
   - Explicitly separated from measurement: applies `thresholds` (`shortlisted_min_score`, `maybe_min_score`), failed-knockout overrides, and `known_weight_ratio >= 0.5` to assign `shortlisted` | `maybe` | `skipped` (`incomplete` is written earlier when a posting has no usable text at all).

## Unified Deterministic Rule Contract

Both `filter.job_post` and `assess.job_post` evaluate `rules.knockout_rules[]` entries where `enabled !== false`. A rule's optional `matchers` object supports four fields:

| Field | Matched against | Matching mode |
|-------|-----------------|---------------|
| `blocked_companies` | `company` | Case-insensitive Unicode word-boundary term match |
| `blocked_keywords` | `title`, `company`, `location`, `description`, `url`, `metadata` | Case-insensitive Unicode word-boundary term match |
| `blocked_title_patterns` | `title` only | Case-insensitive JS regex |
| `blocked_patterns` | Combined text (same fields as `blocked_keywords`) | Case-insensitive JS regex |

Using `blocked_title_patterns` for stack exclusions (e.g., `\\bc\\s*#`, `\\.net\\b`, `\\bcsharp\\b`) avoids false-positive rejections when a relevant posting's description mentions another stack in passing (for example, *"migrating legacy .NET services to Python"*).

Rules are seeded and maintained by [`005_assessment_profiles.sql`](../db/migrations/005_assessment_profiles.sql), [`006_unify_deterministic_rules.sql`](../db/migrations/006_unify_deterministic_rules.sql), and [`007_fix_non_latin_title_regex.sql`](../db/migrations/007_fix_non_latin_title_regex.sql) (which allows en-dash `\u2013` and em-dash `\u2014` in `non_latin_title`).

## Single-Blob Configuration (`assessment_profiles`)

For v0, candidate profile, rules, and thresholds stay in **one versioned row** (`assessment_profiles`: `profile`, `rules`, `thresholds` JSONB columns, with a partial unique index enforcing one active row):

- `profile`: candidate summary, `target_roles`, `core_stack`, `languages`, `location_preferences`, `work_authorization`, `notes`.
- `rules`: `knockout_rules[]` (deterministic `matchers` + LLM `guidance`) and `criteria[]` (`id`, `label`, `guidance`, `weight`, `enabled`).
- `thresholds`: `shortlisted_min_score`, `maybe_min_score`.

A separate multi-table split (raw CV/evidence vs. explicit rules vs. calibration feedback) is deferred until we decide how malleable the assessment flow itself should be.

## Intentionally Deferred Decisions

1. **Neutral job summary / fact sheet vs. fit highlights:** Today the single LLM call outputs assessment `highlights` (why a role fits or misses) rather than a reusable, profile-independent summary/fact sheet of the job itself. Splitting fact extraction from fit scoring is deferred until after initial live calibration.
2. **Three-layer user state split:** Keeping `candidate_evidence` (CV), `explicit_rules` (deterministic + LLM constraints + preferences), and `feedback_history` (user labels/reasons) in separate tables is deferred while `assessment_profiles` remains a single blob.
3. **Flow malleability:** How much of the assessment pipeline itself (steps, prompts, criteria shape) should be user-editable vs. fixed domain logic remains open.
4. **Profile generation / updates from a CV:** [`profile.build`](../n8n/workflows/profile.build.json) is a read-only Form Trigger workflow that drafts an `assessment_profiles.profile` JSON from pasted resume text and optional preferences, outputting `missing_fields` and `suggested_rule_notes` for human review without overwriting Postgres automatically. Activating drafts via a `store` write endpoint or conversational patch flow remains to be built.
5. **Custom evaluation & feedback loop:** Deferred until after personal v0 deployment. We chose **not** to use n8n's built-in Evaluations tab (dataset-driven, workflow-level metrics, 1-workflow limit on Community) in favor of a portable custom approach later:
   - **Evaluate per layer:** Separate deterministic gates/math, LLM rubric fidelity, weights/thresholds, and profile/rule changes instead of scoring assessment as one black box.
   - **Feedback in Postgres:** Record user feedback on specific job assessments (action + short reason tag) to build future eval data organically, keeping everyday clicks separate from cases explicitly promoted to an eval set.
   - **Periodic quality nudges:** Occasionally prompt the user with a tiny mixed sample (`shortlisted`, `maybe`, and `skipped`) to catch silent drift and false skips without review fatigue.
   - **Human-approved tuning:** Turn feedback clusters into proposed profile/rule/threshold changes (*propose → backtest/diff → approve*) rather than silent auto-editing.
   - **Prerequisites when revisited:** Store immutable `assessment_profiles` versions (currently updated in place in `store/src/repositories/profiles_repo.py`) and keep `prompt_version` / `model` provenance accurate (avoiding the hardcoded model fallback in `assess.job_post`'s `Normalize LLM output` node).
