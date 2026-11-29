# n8n workflows (agents)

## Repo JSON is not authoritative

JSON under `.agents/n8n/workflows/` must **not** be used as:

- A reference for live trigger intervals, filters, credentials, or node graphs
- A copy-paste source when building or fixing workflows
- An import input unless a human provides a file exported from the **current** running instance in the same session

Those files are legacy or ad-hoc artifacts. They can disagree with the editor, REST API, and exports.

## Where to read and write

| Action | Use |
|--------|-----|
| Read current definition | n8n MCP (`n8n_get_workflow`, etc.), authenticated `GET /rest/workflows/<id>`, or `docker exec abbot-n8n-1 n8n export:workflow --id=<id>` |
| Apply changes | n8n MCP update tools, the n8n UI, or `import:workflow` only with JSON from an export taken immediately before the edit |
| Verify | Re-fetch via the same channel; do not assume success from UI alone |

Instance: Docker service `n8n` in `docker-compose.yml`, container `abbot-n8n-1`, typically `http://localhost:5678`. MCP is configured in `.cursor/mcp.json` when enabled in Cursor.

## Before editing any n8n workflow

Per [AGENTS.md](../AGENTS.md): export or fetch the **current** workflow from the running instance first so manual UI changes are not lost. Do **not** open or copy from committed or stale `.agents/n8n/workflows/*.json` for that baseline.