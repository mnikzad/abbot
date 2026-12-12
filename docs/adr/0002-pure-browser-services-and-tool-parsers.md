# 0002: Pure Browser Services and Tool-Scoped Extraction

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

During LinkedIn scraper development, LinkedIn-specific `"See more"` / `"Show more"` expansion logic and defensive profile-lock / fallback recovery accumulated inside `services/browser/`, making `PlaywrightBrowserService` and `AgentBrowserService` hard to read and coupling generic browser primitives to one website.

## Decision

1. Keep `services/browser/` strictly generic, linear, and non-defensive: `BrowserService.fetch_page(url, *, after_load=None)` handles navigation and DOM capture only, exposing `after_load` as an Open-Closed extension point.
2. Keep all site-specific DOM interactions and extraction rules in `tools/job_scraper/`:
   - `parser.py` owns `expand_collapsed_description`, `parse_job_html`, `extract_hints`, and primary-content scoping (`<section aria-label="Primary content">`, `<aside>` stripping, clean `apply_url` matching).
   - `models.py` (`JobPage`) owns parsed-vs-raw preference thresholds rather than delegating content selection back to `services/browser/`.

## Consequences

- Future AI-agent or non-job tools can reuse `PlaywrightBrowserService` / `AgentBrowserService` directly without inheriting LinkedIn heuristics.
- Site-specific workarounds and defensive extraction fallbacks stay isolated in `tools/job_scraper/`.
