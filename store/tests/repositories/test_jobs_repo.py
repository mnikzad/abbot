from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from psycopg.errors import ForeignKeyViolation

from core.exceptions import NotFoundError
from domain.models import (
    CommitStageCommand,
    JobPatch,
    JobQuery,
    JobUpsert,
    Stage,
    StageEventInput,
)
from repositories.jobs_repo import JobsRepository
from repositories.profiles_repo import AssessmentProfilesRepository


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
        handler = self._conn.handler
        res = handler(sql, params)
        if isinstance(res, list):
            self._result = res
        elif res is None:
            self._result = []
        else:
            self._result = [res]

    async def fetchone(self) -> dict[str, Any] | None:
        return self._result[0] if self._result else None

    async def fetchall(self) -> list[dict[str, Any]]:
        return list(self._result)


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


async def test_commit_stage_batch_runs_in_single_transaction():
    now = datetime.now(UTC)
    j1, j2 = uuid4(), uuid4()

    def handler(sql: str, params: tuple[Any, ...] | None):
        if "UPDATE jobs" in sql:
            assert params is not None
            return {"id": params[4]}
        if "INSERT INTO job_events" in sql:
            assert params is not None
            return {
                "id": uuid4(),
                "job_id": params[0],
                "stage": params[1],
                "event_type": params[2],
                "status": params[3],
                "payload": {},
                "created_at": now,
            }
        if "INSERT INTO job_current_state" in sql:
            assert params == ([j1, j2],)
            return [
                {
                    "job_id": j1,
                    "filter_status": "passed",
                    "extract_status": "extracted",
                    "assess_status": None,
                    "apply_status": None,
                    "updated_at": now,
                },
                {
                    "job_id": j2,
                    "filter_status": "passed",
                    "extract_status": "extracted",
                    "assess_status": None,
                    "apply_status": None,
                    "updated_at": now,
                },
            ]
        raise AssertionError(f"Unexpected SQL: {sql}")

    db = _FakeDb(handler)
    repo = JobsRepository(db)  # type: ignore[arg-type]

    results = await repo.commit_stage_batch(
        [
            CommitStageCommand(
                job_id=j1,
                job_patch=JobPatch(title="Backend", description="Python role"),
                event=StageEventInput(stage=Stage.EXTRACT, status="extracted"),
            ),
            CommitStageCommand(
                job_id=j2,
                job_patch=JobPatch(title="Fullstack", description="TS + Python"),
                event=StageEventInput(stage=Stage.EXTRACT, status="extracted"),
            ),
        ]
    )

    assert db.tx_count == 1
    assert [r.job_id for r in results] == [j1, j2]
    assert all(r.snapshot.extract_status == "extracted" for r in results)


async def test_commit_stage_batch_empty_skips_db():
    db = _FakeDb(lambda *_: None)
    repo = JobsRepository(db)  # type: ignore[arg-type]
    assert await repo.commit_stage_batch([]) == []
    assert db.tx_count == 0


async def test_commit_stage_upsert_with_only_if_missing_stage():
    now = datetime.now(UTC)
    new_job_id = uuid4()
    ev_id = uuid4()

    def handler(sql: str, params: tuple[Any, ...] | None):
        if "INSERT INTO jobs" in sql:
            return {"id": new_job_id}
        if "WHERE NOT EXISTS" in sql:
            assert params is not None
            assert params[0] == new_job_id
            assert params[1] == "filter"
            return {
                "id": ev_id,
                "job_id": new_job_id,
                "stage": "filter",
                "event_type": "status_change",
                "status": "pending",
                "payload": {"intake": {"title": "SWE"}},
                "created_at": now,
            }
        if "INSERT INTO job_current_state" in sql:
            return [
                {
                    "job_id": new_job_id,
                    "filter_status": "pending",
                    "extract_status": None,
                    "assess_status": None,
                    "apply_status": None,
                    "updated_at": now,
                }
            ]
        raise AssertionError(f"Unexpected SQL: {sql}")

    db = _FakeDb(handler)
    repo = JobsRepository(db)  # type: ignore[arg-type]
    result = await repo.commit_stage(
        CommitStageCommand(
            job_upsert=JobUpsert(
                source="gmail",
                source_id="msg:0",
                raw_url="https://www.linkedin.com/comm/jobs/view/123/",
                title="SWE",
            ),
            event=StageEventInput(
                stage=Stage.FILTER,
                status="pending",
                only_if_missing_stage=True,
            ),
        )
    )
    assert result.job_id == new_job_id
    assert result.event.id == ev_id
    assert result.snapshot.filter_status == "pending"


async def test_commit_stage_missing_job_patch_raises_not_found():
    db = _FakeDb(lambda sql, _params: None)
    repo = JobsRepository(db)  # type: ignore[arg-type]
    with pytest.raises(NotFoundError):
        await repo.commit_stage(
            CommitStageCommand(
                job_id=uuid4(),
                job_patch=JobPatch(description="text"),
                event=StageEventInput(stage=Stage.EXTRACT, status="extracted"),
            )
        )


async def test_commit_stage_fk_violation_raises_not_found():
    def handler(sql: str, _params: tuple[Any, ...] | None):
        if "INSERT INTO job_events" in sql:
            raise ForeignKeyViolation("missing job_id")
        return None

    db = _FakeDb(handler)
    repo = JobsRepository(db)  # type: ignore[arg-type]
    with pytest.raises(NotFoundError):
        await repo.commit_stage(
            CommitStageCommand(
                job_id=uuid4(),
                event=StageEventInput(stage=Stage.FILTER, status="passed"),
            )
        )


async def test_get_and_list_jobs_and_active_profile():
    now = datetime.now(UTC)
    jid = uuid4()
    pid = uuid4()

    def handler(sql: str, params: tuple[Any, ...] | None):
        if "WHERE j.id = %s" in sql:
            return {
                "id": jid,
                "raw_url": "https://example.com/jobs/1",
                "source": "gmail",
                "source_id": "m:0",
                "title": "Engineer",
                "company": "Acme",
                "description": "Build things",
                "raw_payload": {"k": "v"},
                "created_at": now,
                "filter_status": "passed",
                "extract_status": "extracted",
                "assess_status": None,
                "apply_status": None,
            }
        if "WITH params AS" in sql:
            assert params == ("extract", None, None, None, None, "gmail", 25)
            return [
                {
                    "id": jid,
                    "raw_url": "https://example.com/jobs/1",
                    "source": "gmail",
                    "source_id": "m:0",
                    "title": "Engineer",
                    "company": "Acme",
                    "description": None,
                    "raw_payload": {},
                    "created_at": now,
                    "filter_status": "passed",
                    "extract_status": None,
                    "assess_status": None,
                    "apply_status": None,
                }
            ]
        if "FROM assessment_profiles" in sql:
            return {
                "id": pid,
                "name": "default",
                "is_active": True,
                "version": 1,
                "profile": {"summary": "Backend"},
                "rules": {"criteria": []},
                "thresholds": {"shortlisted_min_score": 75},
                "created_at": now,
                "updated_at": now,
            }
        raise AssertionError(f"Unexpected SQL: {sql}")

    db = _FakeDb(handler)
    jobs_repo = JobsRepository(db)  # type: ignore[arg-type]
    profiles_repo = AssessmentProfilesRepository(db)  # type: ignore[arg-type]

    job = await jobs_repo.get_job(jid)
    assert job.id == jid
    assert job.extract_status == "extracted"

    listed = await jobs_repo.list_jobs(
        JobQuery(ready_for_stage=Stage.EXTRACT, source="gmail", limit=25)
    )
    assert len(listed) == 1

    profile = await profiles_repo.get_active_profile()
    assert profile.id == pid
    assert profile.name == "default"
