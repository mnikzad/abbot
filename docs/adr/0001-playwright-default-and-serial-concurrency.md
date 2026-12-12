# 0001: Playwright Default Backend and Serial Concurrency

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

`AgentBrowserService` executes CLI subprocesses sharing a single daemon/tab focus model, requiring a process-wide lock and fragile multi-step commands under concurrent requests. LinkedIn job pages are also CPU- and memory-heavy inside headless Chromium, and n8n's `HTTP Request` `Batching` option is open-loop (it sleeps `batchInterval`, dispatches unawaited requests, and only awaits `Promise.allSettled` at the end), which caused queue buildup and 60s request timeouts.

## Decision

1. Use `PlaywrightBrowserService` (`default_browser_backend = "playwright"`) as the default browser backend over `agent-browser`, keeping `agent-browser` as an explicit selectable alternative.
2. Keep `playwright_max_concurrency = 1` in `toolkit/src/core/config.py`.
3. Pair this in n8n (`extract.job_post`) with closed-loop iteration via `Loop Over Items` (`splitInBatches`, `batchSize: 1`) instead of `HTTP Request` open-loop `Batching`.

## Evidence

Closed-loop A/B benchmark across 8 identical LinkedIn job URLs in `abbot-toolkit-1`:

- `playwright_max_concurrency = 2`: `77.42s` total (`6.2 jobs/min`), `16.89s` avg latency, `352.8%` avg / `613.1%` peak CPU (`8/8` extracted).
- `playwright_max_concurrency = 1`: `26.32s` total (`18.2 jobs/min`), `3.29s` avg latency, `129.6%` avg / `193.7%` peak CPU (`8/8` extracted).

## Consequences

- Parallelizing Chromium tabs inside a single container degrades throughput through CPU contention; scaling scrape concurrency later should scale worker processes/containers rather than raising `playwright_max_concurrency` inside one Chromium instance.
- Any n8n workflow calling `POST /tools/scraper/scrape` for batches must iterate closed-loop (`Loop Over Items`) so items do not queue past the HTTP request timeout.
