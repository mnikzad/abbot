# Database migrations

SQL under `db/migrations/`; applied by `db/migrate.sh` (tracked in `schema_migrations`).

- **Change migrations must be idempotent.**
- **Schema changes must also be reflected in the original create migration** (e.g. `CREATE TABLE`), not only in a later numbered change migration.
- **Local inspection:** Connect with `docker exec abbot-postgres-1 psql -U n8n -d jobs` (core tables: `jobs`, `job_events`, `job_current_state`).