# Coding Standards

Judgement-call rules for code review in `toolkit/`. Mechanical checks (formatting, lint, imports, boundaries) are enforced by `ruff` and `tests/test_architecture.py`.

## Layer Boundaries

- **Pure domain models:** Keep `models.py` (or `models/`) focused on domain state and predicates. Map domain models to API request/response schemas (`schemas.py`) in the application or router layer, not on the model itself.
- **Cohesive domain aggregates:** Group multi-object evaluation state and invariants onto a cohesive domain class (such as `JobPage` or a policy aggregate) rather than scattering 5+ argument module functions across passive dataclasses.
- **Separate measurement from policy:** Keep analytical evaluation/scoring outputs distinct from downstream routing or threshold classification so cutoffs can be tuned without re-running expensive evaluation.
- **Generic `services/`:** Keep `services/` tool-agnostic and reusable across tools. Place domain-specific parsers, detectors, CSS selectors, UI labels (e.g., `"See more"`, `"Easy Apply"`), and business rules inside `tools/<tool>/`—never inline in `services/`.

## Service Design

- **Minimal, linear services:** Keep service implementations small, direct, and easy to read. Avoid defensive fallback ladders, speculative configuration flags, or lock/state heuristics unless a concrete failure requires them.
- **Open-Closed extensibility:** Expose lightweight generic hooks (such as an `after_load` callback) so callers or agents can customize page behavior from the outside while keeping the underlying browser/HTTP service simple.
- **Wrap standard SDKs for non-trivial external clients:** When an integration needs retries/backoff, auth-vs-transient error distinction, or telemetry instrumentation (such as LLM APIs), wrap an established SDK behind a narrow `Protocol` rather than maintaining raw hand-rolled HTTP wrappers.

## Naming & Schemas

- **Domain-specific naming:** Name packages and modules after the responsibility they own rather than generic placeholders.
- **Minimal request/response schemas:** Include only fields required by the active contract; omit speculative parameters carried over from other projects.

## Testing

- **Mirror `src/` under `tests/`:** Organize tests to match the source tree (`tests/core/`, `tests/api/`, `tests/services/...`, `tests/tools/<tool>/`).
- **Avoid duplicating HTTP and handler tests:** Let router tests (`TestClient`) own the HTTP contract and error envelopes, and unit tests own pure `models` predicates/math; keep standalone handler tests only for internal orchestration branches that aren't cleanly covered through HTTP.
- **Test failure and boundary paths:** Alongside happy paths, add direct unit tests for domain model predicates, exception/timeout handling (including subprocess cleanup), and log filters.
