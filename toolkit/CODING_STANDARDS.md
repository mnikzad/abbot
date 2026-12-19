# Toolkit Coding Standards

Tool-server-specific judgement-call rules for `toolkit/`. Shared Python FastAPI service standards live in [../CODING_STANDARDS.md](../CODING_STANDARDS.md). Mechanical checks are enforced by `ruff` and `tests/test_architecture.py`.

## Layer Boundaries

- **Generic `services/`:** Keep `services/` tool-agnostic and reusable across tools. Place domain-specific parsers, detectors, CSS selectors, UI labels (e.g., `"See more"`, `"Easy Apply"`), and business rules inside `tools/<tool>/`—never inline in `services/`.

## Service Design

- **Open-Closed extensibility:** Expose lightweight generic hooks (such as an `after_load` callback) so callers or agents can customize page behavior from the outside while keeping the underlying browser/HTTP service simple.
- **Wrap standard SDKs for non-trivial external clients:** When an integration needs retries/backoff, auth-vs-transient error distinction, or telemetry instrumentation (such as LLM APIs), wrap an established SDK behind a narrow `Protocol` rather than maintaining raw hand-rolled HTTP wrappers.

## Testing

- **Avoid duplicating HTTP and handler tests:** Let router tests (`TestClient`) own the HTTP contract and error envelopes, and unit tests own pure `models` predicates/math; keep standalone handler tests only for internal orchestration branches that aren't cleanly covered through HTTP.
- **Subprocess and log-filter paths:** Include direct unit tests for timeout/exception cleanup (including subprocess cleanup) and log filters.
