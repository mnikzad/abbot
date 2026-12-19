# 0005: Replace Generic `commit-stage` Envelope with Domain-Command `store/` API

- **Status:** Accepted
- **Date:** 2026-12-19

## Context

[ADR-0004](./0004-store-repository-service.md) moved Postgres persistence out of n8n into the standalone `store/` service and eliminated split-write drift via single-transaction writes. However, its initial write contract exposed a single untyped envelope endpoint (`POST /jobs/commit-stage` and `/batch`) accepting arbitrary `{ job_upsert, job_patch, event: { stage, status, payload } }` blobs.

That generic envelope had three drawbacks:

1. **Weak contract enforcement:** Workflows could submit contradictory combinations (e.g., `filter` `passed: false` with `status: "passed"`), invalid `assess_status` strings (such as `"rejected"`), out-of-range scores, or blank descriptions on `extracted` jobs.
2. **Leaky persistence model:** Every n8n `Prepare commit ...` Code node had to know internal table mechanics (`stage`, `event_type`, `only_if_missing_stage`, `job_upsert`, `job_patch`).
3. **Limited read visibility:** Stored assessment judgments lived in `job_events.payload` without a read endpoint on `store/`.

## Decision

1. Replace `POST /jobs/commit-stage` and `/batch` with typed domain-command endpoints (single and `/batch` variants sharing the same atomic repository helpers and returning the same `{ job_id, event, snapshot }` / `{ results: [...] }` envelope):
   - `POST /jobs/intake` and `/jobs/intake/batch` — upserts `(source, raw_url)`, merges `metadata` into `raw_payload.intake`, and emits an idempotent `filter/pending` event (`only_if_missing_stage = true`).
   - `POST /jobs/{job_id}/filter` and `/jobs/filter/batch` — accepts filter/dedupe facts (`passed`, `duplicate`, `reason`, etc.) and derives canonical `filter_status` (`rejected` | `duplicate` | `passed`) server-side.
   - `POST /jobs/{job_id}/extraction` and `/jobs/extraction/batch` — discriminated union on `outcome`:
     - `outcome: "extracted"` patches canonical `jobs` and requires non-empty `description` (verified against live DB: all `467` existing `extract_status = 'extracted'` rows have non-empty descriptions; `0` null, `0` empty).
     - `outcome: "failed" | "unavailable" | "needs_human"` leaves canonical `jobs` untouched and records diagnostic metadata.
   - `POST /jobs/{job_id}/assessment` and `/jobs/assessment/batch` — discriminated union on `recommended_status` (`shortlisted` | `maybe` | `skipped` with `0..100` score bounds, `confidence`, `method`, criteria/knockout results, and provenance; or `incomplete` with `score: null` and non-empty `reason`).
   - `POST /jobs/{job_id}/application-draft` and `/jobs/application-draft/batch` — emits `apply/draft` with `form_prefill`.
2. Add `GET /jobs/{job_id}/events` (optional `?stage=filter|extract|assess|apply`, ordered newest-first) for reading stored event payloads such as assessments.
3. Keep `store/` focused strictly on validation, atomic event emission, and snapshot projection — workflow orchestration (filter rules, scraping, LLM evaluation) stays in n8n.
4. Roll out incrementally by keeping `commit-stage` live until all 5 callers (`intake.gmail_alerts`, `filter.job_post`, `extract.job_post`, `assess.job_post`, `extract.form`) are migrated and exported, then remove `commit-stage` and its unused request schemas.

## Consequences

- Invalid stage statuses, out-of-range scores, and blank extracted descriptions are rejected at the API boundary with `422`.
- n8n Code nodes emit concise domain facts instead of Postgres event envelopes.
- Event payloads (including full assessment judgments) are directly inspectable over HTTP via `GET /jobs/{job_id}/events`.
- Future orchestrators or UIs consume an explicit domain API rather than an internal database write primitive.
