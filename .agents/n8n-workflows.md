# n8n Workflows

## Source of truth vs. Git snapshots

- **Live n8n (`abbot-n8n-1`) is the editing source of truth.** Always read live workflows via `n8n-mcp` before modifying anything.
- `n8n/workflows/*.json` holds **normalized Git snapshots** (volatile fields, `pinData`, and `staticData` stripped) for PR review and reproducibility. Never overwrite live workflows from Git JSON without checking live state first.

## Workflow lifecycle

1. **Edit and test via `n8n-mcp`** (configured under `.agents/plugins/n8n-mcp/`, loading `N8N_MCP_AUTH_TOKEN` from `.env`):
   - If `n8n-mcp` is loaded as an MCP server, call tools directly (`search_workflows`, `get_workflow_details`, `validate_node_config`, `validate_workflow`, `update_workflow`, `publish_workflow`, `test_workflow`, `get_workflow_execution`).
   - Otherwise, drive the stdio bridge over stdin/stdout from the repo root: `python3 .agents/plugins/n8n-mcp/n8n_mcp_stdio.py` (send newline-delimited JSON-RPC `initialize` then `tools/call` messages).
2. **CLI fallback** (only if MCP is unavailable): pipe JSON via `docker exec -i abbot-n8n-1` with `n8n export:workflow` / `import:workflow` (prefer piping over `docker cp` into `/tmp`, which creates root-owned files the `node` user cannot remove). `import:workflow` deactivates workflows, so run `n8n publish:workflow --id=<id>` afterward and verify `"active": true`.
3. **Sync before committing:** Run `./scripts/export-n8n-workflows.sh` after changing any workflow in MCP or the UI so `n8n/workflows/` stays current (also checked automatically by `.githooks/pre-commit` when `abbot-n8n-1` is running).

## Integration gotchas

- **Toolkit backpressure:** `HTTP Request` `Options → Batching` is open-loop (`sleep` + `Promise.allSettled` after firing everything). For serial or concurrency-limited endpoints like `POST /tools/scraper/scrape`, wrap the `HTTP Request` node in `Loop Over Items` (`splitInBatches`, `batchSize: 1`).
