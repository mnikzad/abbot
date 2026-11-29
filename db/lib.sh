#!/bin/bash
# Shared env + psql helpers (source from db/init-database.sh and db/migrate.sh).

db_configure() {
	PGHOST="${PGHOST:-localhost}"
	PGPORT="${PGPORT:-5432}"
	POSTGRES_USER="${POSTGRES_USER:?POSTGRES_USER is required}"
	POSTGRES_JOB_DB="${POSTGRES_JOB_DB:-jobs}"
	POSTGRES_N8N_DB="${POSTGRES_N8N_DB:-${POSTGRES_DB:-postgres}}"
	POSTGRES_BOOTSTRAP_DB="${POSTGRES_BOOTSTRAP_DB:-${POSTGRES_DB:-postgres}}"
}

psql_admin() {
	local dbname="$1"
	shift
	if [ -S /var/run/postgresql/.s.PGSQL.5432 ]; then
		psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER}" --dbname "${dbname}" "$@"
	else
		psql -v ON_ERROR_STOP=1 -h "${PGHOST}" -p "${PGPORT}" --username "${POSTGRES_USER}" --dbname "${dbname}" "$@"
	fi
}

database_exists() {
	local dbname="$1"
	[ "$(psql_admin "${POSTGRES_BOOTSTRAP_DB}" -tAc "SELECT 1 FROM pg_database WHERE datname = '${dbname}'" | tr -d '[:space:]')" = "1" ]
}

role_exists() {
	local rolname="$1"
	[ "$(psql_admin "${POSTGRES_BOOTSTRAP_DB}" -tAc "SELECT 1 FROM pg_roles WHERE rolname = '${rolname}'" | tr -d '[:space:]')" = "1" ]
}