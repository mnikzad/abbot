# Abbot Store Service

Standalone FastAPI + PostgreSQL repository service (`abbot-store-1`) owning canonical persistence, append-only `job_events`, `job_current_state` snapshot projection, and `assessment_profiles` reads for the Abbot pipeline.

## Local development

```bash
cd store
uv sync --extra dev
uv run ruff check src tests
uv run pytest
```
