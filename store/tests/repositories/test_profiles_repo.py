from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from psycopg.types.json import Jsonb

from core.exceptions import ConflictError, NotFoundError
from domain.models import UpdateAssessmentProfileCommand
from repositories.profiles_repo import AssessmentProfilesRepository

_VALID_PROFILE: dict[str, Any] = {
    "summary": "Backend engineer with Python experience.",
    "target_roles": ["Backend Engineer"],
    "core_stack": ["Python", "PostgreSQL"],
    "languages": ["English"],
    "location_preferences": ["Remote"],
    "work_authorization": "EU citizen",
    "notes": "",
}


class _FakeCursor:
    def __init__(self, conn: _FakeConnection) -> None:
        self._conn = conn
        self._result: list[dict[str, Any]] = []

    async def __aenter__(self) -> _FakeCursor:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def execute(self, sql: str, params: tuple[Any, ...] | None = None) -> None:
        self._conn.executed.append((sql.strip(), params))
        res = self._conn.handler(sql, params)
        if isinstance(res, list):
            self._result = res
        elif res is None:
            self._result = []
        else:
            self._result = [res]

    async def fetchone(self) -> dict[str, Any] | None:
        return self._result[0] if self._result else None


class _FakeConnection:
    def __init__(self, handler: Any) -> None:
        self.handler = handler
        self.executed: list[tuple[str, tuple[Any, ...] | None]] = []

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self)


class _FakeDb:
    def __init__(self, handler: Any) -> None:
        self.conn = _FakeConnection(handler)
        self.tx_count = 0

    @asynccontextmanager
    async def connection(self):
        yield self.conn

    @asynccontextmanager
    async def transaction(self):
        self.tx_count += 1
        yield self.conn


async def test_update_active_profile_only_passes_none_for_rules_and_thresholds():
    now = datetime.now(UTC)
    pid = uuid4()
    existing_rules = {"criteria": [{"id": "role_alignment"}]}
    existing_thresholds = {"shortlisted_min_score": 75}

    def handler(sql: str, params: tuple[Any, ...] | None):
        assert "UPDATE assessment_profiles" in sql
        assert params is not None
        assert isinstance(params[0], Jsonb)
        assert params[0].obj == _VALID_PROFILE
        assert params[1] is None
        assert params[2] is None
        assert params[3] is None
        assert params[4] is None
        return {
            "id": pid,
            "name": "default",
            "is_active": True,
            "version": 2,
            "profile": _VALID_PROFILE,
            "rules": existing_rules,
            "thresholds": existing_thresholds,
            "created_at": now,
            "updated_at": now,
        }

    db = _FakeDb(handler)
    repo = AssessmentProfilesRepository(db)  # type: ignore[arg-type]
    record = await repo.update_active_profile(
        UpdateAssessmentProfileCommand(profile=_VALID_PROFILE)
    )

    assert db.tx_count == 1
    assert record.id == pid
    assert record.version == 2
    assert record.rules == existing_rules
    assert record.thresholds == existing_thresholds


async def test_update_active_profile_replaces_rules_thresholds_and_checks_expected_version():
    now = datetime.now(UTC)
    pid = uuid4()
    new_rules = {"knockout_rules": []}
    new_thresholds = {"shortlisted_min_score": 82, "maybe_min_score": 60}

    def handler(sql: str, params: tuple[Any, ...] | None):
        assert "UPDATE assessment_profiles" in sql
        assert params is not None
        assert isinstance(params[1], Jsonb)
        assert params[1].obj == new_rules
        assert isinstance(params[2], Jsonb)
        assert params[2].obj == new_thresholds
        assert params[3] == 5
        assert params[4] == 5
        return {
            "id": pid,
            "name": "default",
            "is_active": True,
            "version": 6,
            "profile": _VALID_PROFILE,
            "rules": new_rules,
            "thresholds": new_thresholds,
            "created_at": now,
            "updated_at": now,
        }

    db = _FakeDb(handler)
    repo = AssessmentProfilesRepository(db)  # type: ignore[arg-type]
    record = await repo.update_active_profile(
        UpdateAssessmentProfileCommand(
            profile=_VALID_PROFILE,
            rules=new_rules,
            thresholds=new_thresholds,
            expected_version=5,
        )
    )

    assert record.version == 6
    assert record.rules == new_rules
    assert record.thresholds == new_thresholds


async def test_update_active_profile_raises_conflict_on_version_mismatch():
    def handler(sql: str, params: tuple[Any, ...] | None):
        if "UPDATE assessment_profiles" in sql:
            assert params is not None
            assert params[3] == 2
            return None
        if "SELECT version" in sql:
            return {"version": 7}
        raise AssertionError(f"Unexpected SQL: {sql}")

    db = _FakeDb(handler)
    repo = AssessmentProfilesRepository(db)  # type: ignore[arg-type]
    with pytest.raises(ConflictError) as exc_info:
        await repo.update_active_profile(
            UpdateAssessmentProfileCommand(profile=_VALID_PROFILE, expected_version=2)
        )

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail == {"expected_version": 2, "current_version": 7}


async def test_update_active_profile_raises_not_found_when_no_active_row():
    def handler(sql: str, _params: tuple[Any, ...] | None):
        if "UPDATE assessment_profiles" in sql:
            return None
        if "SELECT version" in sql:
            return None
        raise AssertionError(f"Unexpected SQL: {sql}")

    db = _FakeDb(handler)
    repo = AssessmentProfilesRepository(db)  # type: ignore[arg-type]
    with pytest.raises(NotFoundError):
        await repo.update_active_profile(
            UpdateAssessmentProfileCommand(profile=_VALID_PROFILE, expected_version=1)
        )
