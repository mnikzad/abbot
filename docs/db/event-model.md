# Jobs DB event model

Canonical design for the abbot pipeline on the **Jobs** database (`jobs` DB credentials in n8n).

## Tables

| Table | Role |
|-------|------|
| `jobs` | Canonical data (no status columns) |
| `job_events` | Append-only stage log (`filter`, `extract`, `assess`, `apply`) |
| `job_current_state` | Snapshot (`filter_status`, `extract_status`, `assess_status`, `apply_status`) |

The current database contains only this event model. Historical migration
versions remain in its `schema_migrations` ledger, but their change files are
omitted from the repository.

## Migrations

- `001_extensions.sql` — UUID support
- `002_jobs.sql` — canonical job data
- `003_job_events.sql` — append-only business event log
- `004_job_current_state.sql` — board read model

Only current create migrations are kept in the repository. The previous
`job_ads`, `extractions`, `assessments`, `applications`, and intake tables were
removed from the live schema and are not recreated on a fresh install.

Apply via `./db/migrate.sh` (or `docker exec` + `psql` on `abbot-postgres-1`).

## Application Repository (`store/`) & n8n

- **`store/` (`abbot-store-1`)** — standalone FastAPI repository service (`http://store:8788` in Compose; [ADR-0004](../adr/0004-store-repository-service.md), [ADR-0005](../adr/0005-domain-command-store-api.md)) owning atomic single-transaction writes behind typed domain-command endpoints (`intake`, `filter`, `extraction`, `assessment`, `application-draft`, each with single and `/batch` variants), snapshot queries (`GET /jobs`), single-job reads (`GET /jobs/{id}`), event reads (`GET /jobs/{id}/events?stage=...`), and active profile reads (`GET /assessment-profiles/active`).
- n8n workflows (`intake.gmail_alerts`, `intake.links`, `filter.job_post`, `filter.deduplicate`, `extract.job_post`, `assess.job_post`, `extract.form`, `apply.job_post`) call `store` over HTTP rather than querying Postgres directly, eliminating split-write drift and the legacy `repo.postgres` workflow.
- Do not treat workflow checkpoints as a replacement for this business event history.

For the current workflow definition, use the running n8n instance as described in [the n8n workflow rules](../../.agents/n8n-workflows.md).
