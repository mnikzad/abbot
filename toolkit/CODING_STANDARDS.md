# Coding Standards

Judgement-call rules for code review in `toolkit/`. Mechanical checks (formatting, lint, imports, boundaries) are enforced by `ruff` and `tests/test_architecture.py`.

## Layer Boundaries

- **Pure domain models:** Keep `models.py` focused on domain state and predicates. Map domain models to API request/response schemas (`schemas.py`) in the application or router layer, not on the model itself.
- **Generic `services/`:** Keep `services/` tool-agnostic and reusable across tools. Place domain-specific parsers, detectors, and business rules inside `tools/<tool>/`.

## Naming & Schemas

- **Domain-specific naming:** Name packages and modules after the responsibility they own rather than generic placeholders.
- **Minimal request/response schemas:** Include only fields required by the active contract; omit speculative parameters carried over from other projects.

## Testing

- **Mirror `src/` under `tests/`:** Organize tests to match the source tree (`tests/core/`, `tests/api/`, `tests/services/...`, `tests/tools/<tool>/`).
- **Test failure and boundary paths:** Alongside happy paths, add direct unit tests for domain model predicates, exception/timeout handling (including subprocess cleanup), and log filters.
