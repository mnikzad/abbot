## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `mnikzad/abbot`. See [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md).

### Triage labels

Use the default five triage labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, and `wontfix`. See [docs/agents/triage-labels.md](docs/agents/triage-labels.md).

### Domain docs

This is a single-context repo. See [docs/agents/domain.md](docs/agents/domain.md).

### Database migrations

See [.agents/database-migrations.md](.agents/database-migrations.md).

### n8n workflows

Do not rely on JSON under `.agents/n8n/workflows/` — it is not authoritative. Use the running instance (`abbot-n8n-1`), n8n MCP, or a fresh `export:workflow`. Full rules: [.agents/n8n-workflows.md](.agents/n8n-workflows.md).

### Coding standards

For `toolkit/` Python services, see [toolkit/CODING_STANDARDS.md](toolkit/CODING_STANDARDS.md).

write the temporary codes and instructions built for on-off jobs in the .scratch directory.