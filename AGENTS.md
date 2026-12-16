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

Edit live workflows via `n8n-mcp` (`.agents/plugins/n8n-mcp/`), then snapshot to `n8n/workflows/` with `./scripts/export-n8n-workflows.sh` before committing. Full rules: [.agents/n8n-workflows.md](.agents/n8n-workflows.md).

### Local stack & checks

For Compose endpoints, Postgres `jobs` DB access, and `toolkit/` lint/test commands, see [.agents/local-dev.md](.agents/local-dev.md).

### Coding standards

For `toolkit/` Python services, see [toolkit/CODING_STANDARDS.md](toolkit/CODING_STANDARDS.md).

### Scratch files

Put one-off scripts, workflow exports, and debug captures in `.scratch/`, and prune finished artifacts with `./scripts/prune-scratch.sh`.