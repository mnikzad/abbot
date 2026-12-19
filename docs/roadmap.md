# Product & Architecture Roadmap

> Living planning note capturing Abbot's milestone sequence, post-v0 feature paths, and architectural principles for keeping the orchestrator swappable.
> Last updated: 2026-12-15

---

## Current Baseline

The core intake-to-extraction spine is operational:

- **Intake & Filtering:** Gmail alert ingestion (`intake.gmail_alerts`), generic link intake ([`intake.links.json`](../n8n/workflows/intake.links.json)), deduplication (`filter.deduplicate`), and pre-filtering ([`filter.job_post.json`](../n8n/workflows/filter.job_post.json)).
- **Extraction:** Closed-loop Playwright scraping via `abbot-toolkit` (`POST /tools/scraper/scrape` with serial concurrency) orchestrated by `extract.job_post`.
- **Persistence:** Append-only event log (`job_events`) and projected board state (`job_current_state`) over canonical `jobs` rows in Postgres ([event model](./db/event-model.md)).
- **Assessment & Skeletons:**
  - [`assess.job_post.json`](../n8n/workflows/assess.job_post.json) implements n8n-native multi-step assessment against versioned `assessment_profiles` ([assessment design](./assessment.md), `db/migrations/005_assessment_profiles.sql`, `db/migrations/006_unify_deterministic_rules.sql`), separating evaluation scoring from triage tier classification (`shortlisted` | `maybe` | `skipped` | `incomplete`). Both `filter.job_post` and `assess.job_post` share the same deterministic knockout matchers from `assessment_profiles`. (Pending live calibration and real candidate profile.)
  - [`apply.job_post.json`](../n8n/workflows/apply.job_post.json) defines the intended HITL prefill skeleton (`extract.form` → approval → prefill → human submit → record), reading `assess_status = shortlisted`.

---

## Milestone 1 (v0): End-to-End Signal Engine & Shortlist

**Goal:** Deliver immediate standalone daily value to a job seeker—turning noisy email alerts into a high-signal, scored shortlist with clear reasoning—without requiring UI or automated submission.

### Scope

1. **Candidate Profile & Assessment Rubric as Data**
   - Move evaluation rules out of hardcoded JS nodes into structured configuration (resume/profile summary, target roles/stack, hard constraints such as visa/location/salary, and weighted preferences).
2. **Two-Stage Job Assessment**
   - **Deterministic gate:** Filter obvious hard-rejects before LLM evaluation to save cost and noise.
   - **Structured LLM evaluation** over Playwright-extracted job descriptions: produce dimension scores, overall score/tier (`shortlist` / `maybe` / `skip`), 3–5 concise **highlights**, **red flags / gaps**, and **`open_questions`** (unknowns not stated in the posting).
   - Align stage status vocabulary (`shortlisted` / `maybe` / `skipped` / `incomplete` in `assess.job_post`, consumed as `shortlisted` by `apply.job_post`).
3. **Shortlist Delivery Surface**
   - Add a lightweight output channel (e.g., daily email digest, Telegram/Slack summary, or generated Markdown/HTML report) with clickable links, scores, highlights, and gaps so results are actionable outside Postgres/n8n.
4. **Calibration Pass**
   - Run real scraped postings end-to-end and tune the rubric until shortlist precision/recall feels trustworthy.

---

## Post-v0 Feature Paths (Recommended Sequence)

### Phase 2 (v0.5): Lightweight Triage UI + Manual URL Intake
- **Why first after v0:** Automated apply and autonomous rule changes both depend on trustworthy assessment quality. A thin UI lets the candidate review shortlists, manage their resume/profile and rules, and record quick triage decisions (*Save / Dismiss / Applied + short reason*). Those labels become ground truth for calibrating assessment.
- **High-leverage connector:** Add a **manual URL drop** (paste a link in UI/chat → `intake.links`) before building any new automated board crawlers.

### Phase 3 (v1.0): Conversational / Agentic Control Plane
- **Concept:** Instead of navigating settings menus or editing workflow nodes manually, a higher-level agent understands the pipeline and lets the user adjust behavior in natural language:
  - Tuning assessment criteria (*"exclude crypto startups"*, *"weight remote EU backend higher"*),
  - Asking diagnostic questions (*"why was job X skipped?"*),
  - Adjusting operational settings (e.g., poll cadence, shortlist thresholds, intake filters),
  - Triggering re-assessment over recent postings after a rule change.

### Phase 4 (v1.5): Application Kit (Pre-Apply Copilot)
- **Concept:** Before tackling fragile ATS browser forms, generate per-job application materials for user-approved shortlisted roles: tailored resume bullet suggestions, draft answers to common screening questions, and a short intro/cover note.
- **Why before browser prefill:** High value with zero browser-automation flakiness, and directly feeds the data needed for later form prefill.

### Phase 5 (v2.0): Supervised HITL Browser Prefill
- **Concept:** Flesh out `extract.form` and [`apply.job_post.json`](../n8n/workflows/apply.job_post.json) to prefill applications in an observable local browser, stopping strictly at a human review checkpoint before submission (preserving the boundary in [tool-boundaries.md](./research/2026-11-03-tool-boundaries.md)).
- **Why later:** ATS portals (Workday, Greenhouse, Lever, LinkedIn, custom forms) have the highest maintenance burden and reputational risk if wrong answers are submitted; it pays off most once shortlist precision is high.

### Opportunistic / Later: Additional Intake Connectors
- Email alerts already aggregate major boards (LinkedIn, Indeed, Wellfound, etc.). Adding board-specific scrapers/connectors multiplies deduplication and DOM maintenance; defer until real coverage gaps appear in Gmail intake.

---

## Cross-Cutting Architecture: Orchestrator Portability & Agentic Readiness

Future plans include evaluating or migrating the underlying workflow engine—such as **LangGraph** or **Temporal**—either within this repository or in separate engine-specific repositories (decision deferred).

To avoid locking product features (UI, agentic control, assessment logic) to n8n:

1. **Keep Domain State & Config Engine-Agnostic in Postgres**
   - Pipeline facts (`jobs`, `job_events`, `job_current_state`) already live in Postgres.
   - Store `candidate_profile`, `assessment_rules`, and `pipeline_settings` (thresholds, blocklists, schedule settings) as data in Postgres—not hardcoded inside n8n JS nodes or workflow JSON.
2. **Never Let an Agent Mutate Workflow Graphs Directly**
   - The conversational agent should read/write declarative config and trigger typed actions via `toolkit` APIs (or shared domain services), rather than editing n8n workflow definitions directly.
   - That makes **both** a visual UI and a conversational agent thin clients over the same config/query contract.
3. **Reserve `toolkit` for Non-Workflow Capabilities ([`toolkit/README.md`](../toolkit/README.md), [ADR-0003](./adr/0003-n8n-native-assessment-workflow.md))**
   - Browser automation, scraping, and future form extraction/prefill stay behind orchestrator-agnostic HTTP/MCP tool boundaries, while multi-step assessment orchestration lives in the workflow engine (`n8n` for v0) over shared Postgres `assessment_profiles` and `job_events` contracts.

---

## Open Decisions

- **v0 shortlist channel & job highlights:** Email digest vs. Telegram/Slack vs. local report, plus job summary/highlights alongside assessment highlights.
- **Orchestrator & repo layout:** Whether future LangGraph / Temporal implementations live alongside `n8n/` in a monorepo (sharing `db/` and `toolkit/`) or in separate repositories consuming `toolkit` + Postgres contracts.
