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

## n8n

- **`repo.postgres`** — event-model operations (`ingest_job_link`, `insert_job_event`, `list_jobs_by_snapshot`, …)
- **Projection** — the n8n workflow uses PostgreSQL SQL to project the latest `(created_at, id)` event per stage into `job_current_state`.
- **`intake.links`** — calls public repo op `list_jobs_by_snapshot` only
- **Write ops** — n8n `repo.postgres`: INSERT `job_events` then project `job_current_state` (two PG nodes; no database projection functions or triggers)
- **Scheduled snapshot repair** — `repo.postgres` finds stale snapshots and routes them through the same update block used by normal writes.

The event insert and snapshot projection are separate database operations. If the
second operation fails, the event remains durable and the repair schedule restores
the read model. Do not treat workflow checkpoints as a replacement for this business
event history.

For the current workflow definition, use the running n8n instance as described in [the n8n workflow rules](../../.agents/n8n-workflows.md).
