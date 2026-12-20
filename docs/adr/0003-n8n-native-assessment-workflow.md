# 0003: Keep Job Assessment Orchestration in n8n

- **Status:** Accepted
- **Date:** 2026-12-15

## Context

When replacing the `heuristic_v1` assessment stub, we initially implemented an LLM-backed `assessor` tool and custom HTTP LLM client inside `toolkit` (`POST /tools/assessor/assess`), intending to keep assessment portable across future orchestrators. In practice, job assessment turned out to be a multi-step, workflow-like operation (`normalize -> deterministic knockouts -> prompt construction -> LLM evaluation -> weighted scoring -> triage tiering`), and hiding that chain inside one `toolkit` endpoint sacrificed per-step execution visibility, retry/replay, and n8n's native AI/OpenTelemetry tracing. Splitting only deterministic steps into `toolkit` while leaving LLM calls in n8n would also create awkward back-and-forth HTTP round-trips for straightforward scoring math.

## Decision

1. Keep the entire `assess.job_post` evaluation pipeline inside **n8n** as inspectable sequential nodes (deterministic knockout gate, prompt builder, native n8n AI/LLM chain with structured output parser, weighted score aggregation, and an explicit downstream **Triage Threshold** classification step).
2. Store candidate profiles, **Knockout Rules**, **Weighted Criteria**, and **Triage Thresholds** as versioned data in Postgres (`assessment_profiles`) rather than hardcoding preferences in workflow expressions.
3. Reserve `toolkit` for capabilities that n8n cannot execute reliably on its own (headless browser automation, Playwright/CDP DOM scraping, future ATS form extraction/prefill), rather than general workflow orchestration or LLM wrappers.

## Considered Options

- **Monolithic `POST /tools/assessor/assess` in `toolkit`:** Implemented and tested first, then dropped. Easy to unit-test in Python, but opaque from n8n without building custom LLM observability, retry policies, and tracing in Python.
- **Hybrid (deterministic knockouts and scoring endpoints in `toolkit`, LLM node in `n8n`):** Rejected because calling `toolkit` before and after an n8n AI node adds disjointed HTTP hops for lightweight pure logic.

## Consequences

- Assessment execution history, node inputs/outputs, model choice, and AI credential management live natively in n8n.
- Core JS Code-node logic inside `n8n/workflows/assess.job_post.json` does not run under `toolkit`'s `pytest` suite and should be tested directly when modified.
- Because evaluation config (`assessment_profiles`) and output events (`job_events`) remain engine-agnostic in Postgres, migrating workflow orchestration to LangGraph or Temporal later only requires re-implementing the assessment graph without changing stored data contracts.
- For the current two-gate flow, unified deterministic matcher contract, and deferred design decisions (summary extraction split, three-layer profile model, malleability), see [docs/assessment.md](../assessment.md).
