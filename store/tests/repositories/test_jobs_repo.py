from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from psycopg.errors import ForeignKeyViolation

from core.exceptions import NotFoundError
from domain.models import (
    ApplicationDraftCommand,
    AssessmentCommand,
    AssessmentMethod,
    AssessmentProvenance,
    AssessStatus,
    ConfidenceLevel,
    ExtractionCommand,
    ExtractOutcome,
    FilterDecisionCommand,
    IntakeCommand,
    JobPatch,
    JobQuery,
    JobUpsert,
    JobWrite,
    KnockoutResult,
    KnockoutVerdict,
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


async def test_execute_writes_batch_runs_in_single_transaction():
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

    results = await repo._execute_writes(
        [
            JobWrite(
                job_id=j1,
                job_patch=JobPatch(title="Backend", description="Python role"),
                event=StageEventInput(stage=Stage.EXTRACT, status="extracted"),
            ),
            JobWrite(
                job_id=j2,
                job_patch=JobPatch(title="Fullstack", description="TS + Python"),
                event=StageEventInput(stage=Stage.EXTRACT, status="extracted"),
            ),
        ]
    )

    assert db.tx_count == 1
    assert [r.job_id for r in results] == [j1, j2]
    assert all(r.snapshot.extract_status == "extracted" for r in results)


async def test_execute_writes_empty_skips_db():
    db = _FakeDb(lambda *_: None)
    repo = JobsRepository(db)  # type: ignore[arg-type]
    assert await repo._execute_writes([]) == []
    assert db.tx_count == 0


async def test_execute_writes_upsert_with_only_if_missing_stage():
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
    results = await repo._execute_writes(
        [
            JobWrite(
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
        ]
    )
    result = results[0]
    assert result.job_id == new_job_id
    assert result.event.id == ev_id
    assert result.snapshot.filter_status == "pending"


async def test_execute_writes_missing_job_patch_raises_not_found():
    db = _FakeDb(lambda sql, _params: None)
    repo = JobsRepository(db)  # type: ignore[arg-type]
    with pytest.raises(NotFoundError):
        await repo._execute_writes(
            [
                JobWrite(
                    job_id=uuid4(),
                    job_patch=JobPatch(description="text"),
                    event=StageEventInput(stage=Stage.EXTRACT, status="extracted"),
                )
            ]
        )


async def test_execute_writes_fk_violation_raises_not_found():
    def handler(sql: str, _params: tuple[Any, ...] | None):
        if "INSERT INTO job_events" in sql:
            raise ForeignKeyViolation("missing job_id")
        return None

    db = _FakeDb(handler)
    repo = JobsRepository(db)  # type: ignore[arg-type]
    with pytest.raises(NotFoundError):
        await repo._execute_writes(
            [
                JobWrite(
                    job_id=uuid4(),
                    event=StageEventInput(stage=Stage.FILTER, status="passed"),
                )
            ]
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


async def test_list_events_filters_stage_and_checks_job_exists():
    now = datetime.now(UTC)
    jid = uuid4()
    ev_id = uuid4()

    def handler(sql: str, params: tuple[Any, ...] | None):
        if "SELECT 1 FROM jobs WHERE id = %s" in sql:
            return {"?column?": 1} if params == (jid,) else None
        if "FROM job_events" in sql and "ORDER BY created_at DESC" in sql:
            assert params == (jid, "assess", "assess")
            return [
                {
                    "id": ev_id,
                    "job_id": jid,
                    "stage": "assess",
                    "event_type": "status_change",
                    "status": "maybe",
                    "payload": {"score": 68},
                    "created_at": now,
                }
            ]
        raise AssertionError(f"Unexpected SQL: {sql}")

    db = _FakeDb(handler)
    jobs_repo = JobsRepository(db)  # type: ignore[arg-type]

    events = await jobs_repo.list_events(jid, stage=Stage.ASSESS)
    assert len(events) == 1
    assert events[0].id == ev_id
    assert events[0].stage == Stage.ASSESS
    assert events[0].payload == {"score": 68}

    with pytest.raises(NotFoundError):
        await jobs_repo.list_events(uuid4())


async def test_domain_command_repo_methods():
    now = datetime.now(UTC)
    jid = uuid4()
    seen_events: list[tuple[str, str, str, dict[str, Any]]] = []
    upsert_calls = 0
    patch_calls = 0

    def handler(sql: str, params: tuple[Any, ...] | None):
        nonlocal upsert_calls, patch_calls
        if "INSERT INTO jobs" in sql:
            upsert_calls += 1
            return {"id": jid}
        if "UPDATE jobs" in sql:
            patch_calls += 1
            return {"id": jid}
        if "WHERE NOT EXISTS" in sql:
            assert params is not None
            seen_events.append((params[1], params[3], "if_missing", params[4].obj))
            return {
                "id": uuid4(),
                "job_id": jid,
                "stage": params[1],
                "event_type": params[2],
                "status": params[3],
                "payload": params[4].obj,
                "created_at": now,
            }
        if "INSERT INTO job_events" in sql:
            assert params is not None
            seen_events.append((params[1], params[3], "always", params[4].obj))
            return {
                "id": uuid4(),
                "job_id": jid,
                "stage": params[1],
                "event_type": params[2],
                "status": params[3],
                "payload": params[4].obj,
                "created_at": now,
            }
        if "INSERT INTO job_current_state" in sql:
            return [
                {
                    "job_id": jid,
                    "filter_status": "passed",
                    "extract_status": "extracted",
                    "assess_status": "shortlisted",
                    "apply_status": "draft",
                    "updated_at": now,
                }
            ]
        raise AssertionError(f"Unexpected SQL: {sql}")

    db = _FakeDb(handler)
    repo = JobsRepository(db)  # type: ignore[arg-type]

    r_intake = await repo.record_intake(
        IntakeCommand(
            source="gmail",
            source_id="m:0",
            raw_url="https://example.com/1",
            title="SWE",
            metadata={"provider": "linkedin_job_alert"},
        )
    )
    assert r_intake.job_id == jid
    assert upsert_calls == 1
    assert seen_events[-1][0:3] == ("filter", "pending", "if_missing")

    await repo.record_filter(
        FilterDecisionCommand(
            job_id=jid,
            passed=True,
            duplicate=True,
            canonical_url="https://example.com/1",
            dedupe_reason="duplicate_in_batch",
            reason="email_snippet_ok",
            profile_version=3,
        )
    )
    assert seen_events[-1][0:2] == ("filter", "duplicate")
    assert seen_events[-1][3]["dedupe"]["duplicate"] is True

    await repo.record_extraction_batch(
        [
            ExtractionCommand(
                job_id=jid,
                outcome=ExtractOutcome.EXTRACTED,
                title="Senior SWE",
                description="Full job description text.",
            ),
            ExtractionCommand(
                job_id=jid,
                outcome=ExtractOutcome.FAILED,
                reason="timeout",
                error="timed out",
            ),
        ]
    )
    assert patch_calls == 1
    assert seen_events[-2][0:2] == ("extract", "extracted")
    assert seen_events[-1][0:2] == ("extract", "failed")
    assert seen_events[-1][3]["reason"] == "timeout"

    await repo.record_assessment(
        AssessmentCommand(
            job_id=jid,
            recommended_status=AssessStatus.SHORTLISTED,
            score=85.0,
            confidence=ConfidenceLevel.HIGH,
            method=AssessmentMethod.LLM_RUBRIC,
            knockout_results=(
                KnockoutResult(
                    id="non_latin_title",
                    label="Non-Latin",
                    verdict=KnockoutVerdict.MET,
                    passed=True,
                    evidence="Passed deterministic gate.",
                    matched_deterministically=True,
                ),
            ),
            provenance=AssessmentProvenance(
                profile_version=3,
                model="models/gemini-3.1-flash-lite",
            ),
        )
    )
    assert seen_events[-1][0:2] == ("assess", "shortlisted")
    assert seen_events[-1][3]["provenance"]["model"] == "models/gemini-3.1-flash-lite"

    await repo.record_application_draft(
        ApplicationDraftCommand(job_id=jid, form_prefill={"version": "stub_v1"})
    )
    assert seen_events[-1][0:2] == ("apply", "draft")
    assert seen_events[-1][3] == {"form_prefill": {"version": "stub_v1"}}


async def test_batch_rollback_propagates_db_error():
    class _FailingDb(_FakeDb):
        def __init__(self, handler: Any) -> None:
            super().__init__(handler)
            self.rolled_back = False

        @asynccontextmanager
        async def transaction(self):
            self.tx_count += 1
            try:
                yield self.conn
            except Exception:
                self.rolled_back = True
                raise

    def handler(sql: str, _params: tuple[Any, ...] | None):
        if "INSERT INTO job_events" in sql:
            raise ForeignKeyViolation("missing job")
        return None

    db = _FailingDb(handler)
    repo = JobsRepository(db)  # type: ignore[arg-type]
    with pytest.raises(NotFoundError):
        await repo.record_filter_batch(
            [
                FilterDecisionCommand(job_id=uuid4(), passed=True, reason="email_snippet_ok"),
            ]
        )
    assert db.tx_count == 1
    assert db.rolled_back is True
