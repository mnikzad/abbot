#!/bin/bash
set -e

# Cluster setup: n8n + jobs databases + app role grants (idempotent).
# Docker: /docker-entrypoint-initdb.d/00-init-database.sh
# Manual: set -a && source .env && set +a && export PGPASSWORD="${POSTGRES_PASSWORD}" && ./db/init-database.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
source "${SCRIPT_DIR}/lib.sh"

print_plan() {
	echo "=== db/init-database.sh ==="
	echo "bootstrap database: ${POSTGRES_DB:-postgres} (user: ${POSTGRES_USER})"
	echo "n8n database:       ${POSTGRES_N8N_DB}"
	echo "job database:         ${POSTGRES_JOB_DB}"
	echo ""
	echo "Steps:"
	echo "  1. Ensure n8n database \"${POSTGRES_N8N_DB}\" exists (CREATE DATABASE if missing)"
	echo "  2. Ensure job database \"${POSTGRES_JOB_DB}\" exists (CREATE DATABASE if missing)"
	if [ -n "${POSTGRES_NON_ROOT_USER:-}" ] && [ -n "${POSTGRES_NON_ROOT_PASSWORD:-}" ]; then
		if [ "${POSTGRES_NON_ROOT_USER}" = "${POSTGRES_USER}" ]; then
			echo "  3. App user \"${POSTGRES_NON_ROOT_USER}\" is cluster owner — skip CREATE USER"
		else
			echo "  3. Ensure app role \"${POSTGRES_NON_ROOT_USER}\" exists (CREATE if missing)"
		fi
		echo "  4. Grant database privileges on \"${POSTGRES_N8N_DB}\" and \"${POSTGRES_JOB_DB}\""
		echo "  5. Grant CREATE on schema public in both databases"
	else
		echo "  3. Skip app user setup (POSTGRES_NON_ROOT_USER / POSTGRES_NON_ROOT_PASSWORD not set)"
	fi
	echo ""
}

ensure_n8n_database() {
	if database_exists "${POSTGRES_N8N_DB}"; then
		echo "database ${POSTGRES_N8N_DB} already exists"
	else
		echo "creating database ${POSTGRES_N8N_DB}"
		psql_admin "${POSTGRES_BOOTSTRAP_DB}" -c "CREATE DATABASE \"${POSTGRES_N8N_DB}\""
	fi
}

ensure_job_database() {
	if database_exists "${POSTGRES_JOB_DB}"; then
		echo "database ${POSTGRES_JOB_DB} already exists"
	else
		echo "creating database ${POSTGRES_JOB_DB}"
		psql_admin "${POSTGRES_BOOTSTRAP_DB}" -c "CREATE DATABASE \"${POSTGRES_JOB_DB}\""
	fi
}

ensure_app_user() {
	if [ -z "${POSTGRES_NON_ROOT_USER:-}" ] || [ -z "${POSTGRES_NON_ROOT_PASSWORD:-}" ]; then
		echo "SETUP INFO: No Environment variables given!"
		return 0
	fi

	if [ "${POSTGRES_NON_ROOT_USER}" = "${POSTGRES_USER}" ]; then
		echo "app user ${POSTGRES_NON_ROOT_USER} is POSTGRES_USER — skipping CREATE USER"
	elif role_exists "${POSTGRES_NON_ROOT_USER}"; then
		echo "role ${POSTGRES_NON_ROOT_USER} already exists — skipping CREATE USER"
	else
		echo "creating role ${POSTGRES_NON_ROOT_USER}"
		psql_admin "${POSTGRES_BOOTSTRAP_DB}" <<-EOSQL
			CREATE USER ${POSTGRES_NON_ROOT_USER} WITH PASSWORD '${POSTGRES_NON_ROOT_PASSWORD}';
		EOSQL
	fi

	psql_admin "${POSTGRES_N8N_DB}" <<-EOSQL
		GRANT ALL PRIVILEGES ON DATABASE ${POSTGRES_N8N_DB} TO ${POSTGRES_NON_ROOT_USER};
		GRANT ALL PRIVILEGES ON DATABASE ${POSTGRES_JOB_DB} TO ${POSTGRES_NON_ROOT_USER};
		GRANT CREATE ON SCHEMA public TO ${POSTGRES_NON_ROOT_USER};
	EOSQL
	psql_admin "${POSTGRES_JOB_DB}" <<-EOSQL
		GRANT CREATE ON SCHEMA public TO ${POSTGRES_NON_ROOT_USER};
	EOSQL
}

main() {
	db_configure
	print_plan
	ensure_n8n_database
	ensure_job_database
	ensure_app_user
}

main "$@"