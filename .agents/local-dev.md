# Local Stack & Checks

Reference for running checks and inspecting the local Docker Compose stack (`docker-compose.yml`).

## Toolkit checks

Enable the repo pre-commit hook once per clone:

```bash
git config core.hooksPath .githooks
```

Run checks from `toolkit/` (enforced by `.githooks/pre-commit` and `.github/workflows/ci.yml`):

```bash
cd toolkit
uv run ruff check src tests scripts
uv run pytest
```

If `shellcheck` is installed, lint `scripts/*.sh`, `toolkit/scripts/*.sh`, `toolkit/scripts/drivers/*.sh`, and `.githooks/pre-commit`.
To sync live n8n workflow snapshots into `n8n/workflows/`: `./scripts/export-n8n-workflows.sh` (or `--check` to verify no drift).

## Local containers & endpoints

- **Toolkit API (`abbot-toolkit-1`):** `http://127.0.0.1:8787` (`GET /health`, `GET /tools`, `POST /tools/<slug>/...`). `./toolkit/src` is bind-mounted with `uvicorn --reload`.
- **n8n (`abbot-n8n-1`):** `http://localhost:5678` (MCP Streamable HTTP at `/mcp-server/http`, bridged by `.agents/plugins/n8n-mcp/`).
- **Postgres (`abbot-postgres-1`):** job pipeline database is `jobs` under user `n8n`:
  ```bash
  docker exec abbot-postgres-1 psql -U n8n -d jobs
  ```
  Core tables: `jobs`, `job_events`, `job_current_state`.
