from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from core.db import Database
from core.exceptions import ConflictError, NotFoundError
from domain.models import AssessmentProfileRecord, UpdateAssessmentProfileCommand

_GET_ACTIVE_PROFILE_SQL = """
SELECT
  id,
  name,
  is_active,
  version,
  profile,
  rules,
  thresholds,
  created_at,
  updated_at
FROM assessment_profiles
WHERE is_active = true
ORDER BY updated_at DESC, created_at DESC
LIMIT 1
"""

_UPDATE_ACTIVE_PROFILE_SQL = """
UPDATE assessment_profiles
SET
  profile = %s,
  rules = COALESCE(%s, rules),
  thresholds = COALESCE(%s, thresholds),
  version = version + 1,
  updated_at = now()
WHERE is_active = true
  AND (%s::int IS NULL OR version = %s::int)
RETURNING
  id,
  name,
  is_active,
  version,
  profile,
  rules,
  thresholds,
  created_at,
  updated_at
"""

_GET_ACTIVE_VERSION_SQL = """
SELECT version
FROM assessment_profiles
WHERE is_active = true
ORDER BY updated_at DESC, created_at DESC
LIMIT 1
"""


def _row_to_record(row: dict[str, Any]) -> AssessmentProfileRecord:
    return AssessmentProfileRecord(
        id=row["id"],
        name=row["name"],
        is_active=row["is_active"],
        version=row["version"],
        profile=row["profile"] or {},
        rules=row["rules"] or {},
        thresholds=row["thresholds"] or {},
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class AssessmentProfilesRepository:
    """PostgreSQL repository for versioned assessment profiles."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def get_active_profile(self) -> AssessmentProfileRecord:
        """Return the active assessment profile, or raise NotFoundError if none is active."""
        async with self._db.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(_GET_ACTIVE_PROFILE_SQL)
                row = await cur.fetchone()
        if row is None:
            raise NotFoundError("No active assessment profile found")
        return _row_to_record(row)

    async def update_active_profile(
        self, command: UpdateAssessmentProfileCommand
    ) -> AssessmentProfileRecord:
        """Atomically update the active profile, bumping version and updated_at."""
        async with self._db.transaction() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    _UPDATE_ACTIVE_PROFILE_SQL,
                    (
                        Jsonb(command.profile),
                        Jsonb(command.rules) if command.rules is not None else None,
                        Jsonb(command.thresholds) if command.thresholds is not None else None,
                        command.expected_version,
                        command.expected_version,
                    ),
                )
                row = await cur.fetchone()
                if row is not None:
                    return _row_to_record(row)

                await cur.execute(_GET_ACTIVE_VERSION_SQL)
                active_row = await cur.fetchone()

        if active_row is None:
            raise NotFoundError("No active assessment profile found")

        raise ConflictError(
            f"Active assessment profile version mismatch: expected {command.expected_version}, "
            f"current {active_row['version']}",
            detail={
                "expected_version": command.expected_version,
                "current_version": active_row["version"],
            },
        )
