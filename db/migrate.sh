#!/bin/bash
set -e

# Job-pipeline schema migrations (tracked in schema_migrations).
# Docker: /docker-entrypoint-initdb.d/01-migrate.sh (after init-database.sh)
# Manual: set -a && source .env && set +a && export PGPASSWORD="${POSTGRES_PASSWORD}" && ./db/migrate.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MIGRATIONS_DIR="${MIGRATIONS_DIR:-/migrations}"
if [ ! -d "${MIGRATIONS_DIR}" ]; then
	MIGRATIONS_DIR="${SCRIPT_DIR}/migrations"
fi

# shellcheck source=lib.sh
source "${SCRIPT_DIR}/lib.sh"

print_plan() {
	local pending_only="$1"
	echo "=== db/migrate.sh ==="
	echo "job database: ${POSTGRES_JOB_DB} (user: ${POSTGRES_USER})"
	echo "migrations:   ${MIGRATIONS_DIR}"
	echo ""
	echo "Steps:"
	echo "  1. Ensure job database \"${POSTGRES_JOB_DB}\" is reachable"
	echo "  2. Ensure schema_migrations table"
	if [ "${pending_only}" -eq 1 ]; then
		echo "  3. List pending migration files (--pending; no changes applied)"
	else
		echo "  3. Apply pending SQL migrations in order"
	fi
	echo ""
}

ensure_schema_migrations() {
	psql_admin "${POSTGRES_JOB_DB}" <<-EOSQL
		CREATE TABLE IF NOT EXISTS schema_migrations (
		    version TEXT PRIMARY KEY,
		    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
		);
	EOSQL
}

is_applied() {
	local version="$1"
	local found
	found="$(psql_admin "${POSTGRES_JOB_DB}" -tAc "SELECT 1 FROM schema_migrations WHERE version = '${version}' LIMIT 1" | tr -d '[:space:]')"
	[ "${found}" = "1" ]
}

list_pending() {
	for f in $(ls -1 "${MIGRATIONS_DIR}"/*.sql 2>/dev/null | sort); do
		local version
		version="$(basename "$f")"
		if ! is_applied "$version"; then
			echo "$version"
		fi
	done
}

apply_migrations() {
	local files
	files=$(ls -1 "${MIGRATIONS_DIR}"/*.sql 2>/dev/null | sort)
	if [ -z "${files}" ]; then
		echo "no migration files in ${MIGRATIONS_DIR}" >&2
		exit 1
	fi

	local applied=0
	for f in ${files}; do
		local version
		version="$(basename "$f")"
		if is_applied "$version"; then
			continue
		fi
		echo "apply ${version}"
		psql_admin "${POSTGRES_JOB_DB}" -f "$f"
		psql_admin "${POSTGRES_JOB_DB}" -c "INSERT INTO schema_migrations (version) VALUES ('${version}')"
		applied=$((applied + 1))
	done
	if [ "${applied}" -eq 0 ]; then
		echo "no pending migrations"
	fi
}

main() {
	local pending_only=0
	for arg in "$@"; do
		if [ "$arg" = "--pending" ]; then
			pending_only=1
		fi
	done

	db_configure

	if ! database_exists "${POSTGRES_JOB_DB}"; then
		echo "ERROR: database \"${POSTGRES_JOB_DB}\" does not exist — run ./db/init-database.sh first" >&2
		exit 1
	fi

	print_plan "${pending_only}"
	ensure_schema_migrations

	if [ "${pending_only}" -eq 1 ]; then
		list_pending
		exit 0
	fi

	apply_migrations
}

main "$@"