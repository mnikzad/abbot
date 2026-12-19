# Coding Standards

Shared judgement-call rules for code review across Python FastAPI services (`toolkit/`, `store/`). Mechanical checks (formatting, lint, imports, layer boundaries) are enforced by `ruff` and each service's `tests/test_architecture.py`. Service-specific rules live alongside the service (e.g., [toolkit/CODING_STANDARDS.md](toolkit/CODING_STANDARDS.md)).

## Layer Boundaries

- **Pure domain models:** Keep `domain/` / `models.py` focused on domain state and predicates. Map domain models to API request/response schemas (`schemas.py`) in the API/router layer, not on the model itself.
- **Cohesive domain aggregates:** Group multi-object evaluation state and invariants onto a cohesive domain class rather than scattering 5+ argument module functions across passive dataclasses.
- **Separate measurement from policy:** Keep analytical evaluation/scoring outputs distinct from downstream routing or threshold classification so cutoffs can be tuned without re-running expensive evaluation.

## Service Design

- **Minimal, linear services:** Keep service and repository implementations small, direct, and easy to read. Avoid defensive fallback ladders, speculative configuration flags, or lock/state heuristics unless a concrete failure requires them.

## Naming & Schemas

- **Domain-specific naming:** Name packages, modules, and services after the responsibility they own rather than generic placeholders.
- **Minimal request/response schemas:** Include only fields required by the active contract; omit speculative parameters carried over from other projects.

## Testing

- **Mirror `src/` under `tests/`:** Organize tests to match the source tree (`tests/core/`, `tests/domain/`, `tests/api/`, etc.).
- **Test failure and boundary paths:** Alongside happy paths, add direct unit tests for domain model predicates, validation/exception handling, and boundary conditions.
