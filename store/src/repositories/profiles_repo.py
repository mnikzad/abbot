from __future__ import annotations

from core.db import Database
from core.exceptions import NotFoundError
from domain.models import AssessmentProfileRecord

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
