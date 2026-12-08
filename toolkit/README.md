# Abbot Toolkit Service

Orchestrator-agnostic, MCP-like FastAPI tool server for Abbot. Currently exposes the tiered `scraper` tool (`httpx` + BeautifulSoup Tier 1, headless `agent-browser` Tier 2) with shared engines under `src/services/` ready for Phase 2 interactive browser tools.

## Endpoints

- `GET /health` — Service readiness, `agent-browser` availability, active `profile_dir` / `cdp_url`, and per-tool health.
- `GET /tools` — Tool discovery returning registered tool metadata and JSON input/output schemas.
- `POST /tools/scraper/scrape` — Scrapes a job posting URL (`{"job_id": "...", "url": "...", "backend": "auto|http|agent_browser"}`).

All responses propagate `X-Request-ID` in headers and structured JSON logs, and all `422`/`500`/`502`/`503` errors return a uniform `{"error": {"type", "message", "tool", "detail"}}` envelope.

## Local Development

```bash
cd toolkit
uv sync --extra dev
uv run uvicorn --app-dir src main:app --host 127.0.0.1 --port 8787
```

Verify discovery and scraping:

```bash
curl -s http://127.0.0.1:8787/health | jq
curl -s http://127.0.0.1:8787/tools | jq
```

## Docker Compose (Recommended with n8n)

The root `docker-compose.yml` runs `abbot-toolkit-1` on the Compose network at `http://toolkit:8787` (and binds `127.0.0.1:8787:8787` for local inspection) with a dedicated named volume `toolkit_profiles:/profiles` outside `.data/`.

```bash
docker compose up -d --build toolkit
```

n8n workflows call `http://toolkit:8787/tools/scraper/scrape`.

## Persistent Browser Profile & Optional Host Chrome (`TOOLKIT_CDP_URL`)

- **Containerized profile mode (default):** `TOOLKIT_PROFILE_DIR=/profiles/default` persists cookies and session state in the `toolkit_profiles` Docker volume.
- **Local profile mode:** Defaults to `~/.abbot/profiles/default`.
- **Host Chrome CDP attachment (optional):** Start Chrome with `--remote-debugging-port=9222` and set `TOOLKIT_CDP_URL=http://host.docker.internal:9222` (or `http://127.0.0.1:9222` when running locally). When `TOOLKIT_CDP_URL` is set, `AgentBrowserService` passes `--cdp` instead of `--profile`.

## Running Tests

```bash
cd toolkit
uv run pytest -v
```
