# 0004: Extract Postgres Repository into Standalone `store/` Service

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

Pipeline persistence (`jobs`, `job_events`, `job_current_state`, and `assessment_profiles`) previously lived inside the `repo.postgres` n8n sub-workflow (`n8n/workflows/repo.postgres.json`). Implementing a repository layer in n8n created three recurring problems:

1. **Silent batch/item-pairing bugs:** Code nodes without explicit `runOnceForEachItem` mode silently dropped items 2..N in multi-item batches without failing.
2. **Split transactions:** Writing to `jobs`, appending `job_events`, and projecting `job_current_state` ran in separate n8n Postgres nodes (separate transactions), requiring a scheduled snapshot repair job to reconcile partial failures.
3. **Weak testability and contract checks:** SQL and JS payload-shaping glue inside n8n JSON could not be type-checked, linted, or tested under `pytest`.

At the same time, [ADR-0003](./0003-n8n-native-assessment-workflow.md) and the browser boundary keep `toolkit/` stateless (no database credentials or persistence concerns).

## Decision

1. Extract the Postgres repository into a standalone FastAPI service under `store/` (`abbot-store-1` in `docker-compose.yml`, port `8788`), separate from `toolkit/`.
2. Execute each `commit-stage` and `commit-stage/batch` write (`jobs` upsert/patch + `job_events` insert + set-based `job_current_state` projection) inside a single ACID PostgreSQL transaction.
3. Expose typed REST endpoints (`GET /health`, `GET /jobs`, `GET /jobs/{job_id}`, `POST /jobs/commit-stage`, `POST /jobs/commit-stage/batch`, `GET /assessment-profiles/active`) with Pydantic v2 validation and a `pytest` + `ruff` suite.
4. Keep workflow orchestration (triggers, schedules, scraping orchestration, LLM assessment chains, HITL pauses) in `n8n` (calling `store` via `HTTP Request`), preserving orchestrator portability for future UIs or alternative runtimes.

## Consequences

- `toolkit/` remains stateless with zero database dependencies or credentials.
- `store/` owns all repository logic, atomic snapshot projection, and `pytest` unit/API coverage.
- All n8n pipeline workflows (`intake.gmail_alerts`, `intake.links`, `filter.job_post`, `filter.deduplicate`, `extract.job_post`, `assess.job_post`, `extract.form`, `apply.job_post`) call `http://store:8788` directly, and the legacy `repo.postgres` workflow has been removed.
