# Database migrations

SQL under `db/migrations/`; applied by `db/migrate.sh` (tracked in `schema_migrations`).

- **Change migrations must be idempotent.**
- **Schema changes must also be reflected in the original create migration** (e.g. `CREATE TABLE`), not only in a later numbered change migration.