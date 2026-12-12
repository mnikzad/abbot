# n8n Workflows

## Source of truth vs. Git snapshots

- **Live n8n (`abbot-n8n-1`) is the editing source of truth.** Always read live workflows via `n8n-mcp` before modifying anything.
- `n8n/workflows/*.json` holds **normalized Git snapshots** (volatile fields, `pinData`, and `staticData` stripped) for PR review and reproducibility. Never overwrite live workflows from Git JSON without checking live state first.

## Workflow lifecycle

1. **Edit and test via `n8n-mcp`** (configured for all agents under `.agents/plugins/n8n-mcp/`, loading `N8N_MCP_AUTH_TOKEN` from `.env`):
   - Inspect/validate: `search_workflows`, `get_workflow_details`, `validate_node_config`, `validate_workflow`.
   - Modify and publish: `update_workflow` → `publish_workflow` → `test_workflow` / `get_workflow_execution`.
2. **CLI fallback** (only if MCP is unavailable): `docker exec abbot-n8n-1 n8n export:workflow` / `import:workflow`. Remember that `import:workflow` deactivates a workflow, so always run `n8n publish:workflow --id=<id>` afterward and verify `"active": true`.
3. **Sync before committing:** Run `./scripts/export-n8n-workflows.sh` after changing any workflow in MCP or the UI so `n8n/workflows/` stays current (also checked automatically by `.githooks/pre-commit` when `abbot-n8n-1` is running).

## Integration gotchas

- **Toolkit backpressure:** `HTTP Request` `Options → Batching` is open-loop (`sleep` + `Promise.allSettled` after firing everything). For serial or concurrency-limited endpoints like `POST /tools/scraper/scrape`, wrap the `HTTP Request` node in `Loop Over Items` (`splitInBatches`, `batchSize: 1`).
