from __future__ import annotations

from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.errors import ForeignKeyViolation
from psycopg.types.json import Jsonb

from core.db import Database
from core.exceptions import NotFoundError
from domain.models import (
    ApplicationDraftCommand,
    AssessmentCommand,
    ExtractionCommand,
    ExtractOutcome,
    FilterDecisionCommand,
    FilterStatus,
    IntakeCommand,
    JobEventRecord,
    JobPatch,
    JobQuery,
    JobRecord,
    JobSnapshot,
    JobUpsert,
    JobWrite,
    Stage,
    StageCommandResult,
    StageEventInput,
)

_UPSERT_JOB_SQL = """
INSERT INTO jobs (raw_url, source, source_id, title, company, description, raw_payload)
VALUES (%s, %s, %s, %s, %s, %s, COALESCE(%s, '{}'::jsonb))
ON CONFLICT (source, raw_url) DO UPDATE SET
  source_id = COALESCE(EXCLUDED.source_id, jobs.source_id),
  raw_payload = jobs.raw_payload || EXCLUDED.raw_payload,
  title = COALESCE(EXCLUDED.title, jobs.title),
  company = COALESCE(EXCLUDED.company, jobs.company)
RETURNING id
"""

_PATCH_JOB_SQL = """
UPDATE jobs
SET
  title = COALESCE(%s, title),
  company = COALESCE(%s, company),
  description = COALESCE(%s, description),
  raw_payload = raw_payload || COALESCE(%s, '{}'::jsonb)
WHERE id = %s
RETURNING id
"""

_INSERT_EVENT_SQL = """
INSERT INTO job_events (job_id, stage, event_type, status, payload)
VALUES (%s, %s, %s, %s, COALESCE(%s, '{}'::jsonb))
RETURNING id, job_id, stage, event_type, status, payload, created_at
"""

_INSERT_EVENT_IF_MISSING_SQL = """
WITH ins AS (
  INSERT INTO job_events (job_id, stage, event_type, status, payload)
  SELECT %s, %s, %s, %s, COALESCE(%s, '{}'::jsonb)
  WHERE NOT EXISTS (
    SELECT 1 FROM job_events e WHERE e.job_id = %s AND e.stage = %s
  )
  RETURNING id, job_id, stage, event_type, status, payload, created_at
)
SELECT id, job_id, stage, event_type, status, payload, created_at FROM ins
UNION ALL
SELECT e.id, e.job_id, e.stage, e.event_type, e.status, e.payload, e.created_at
FROM job_events e
WHERE e.job_id = %s AND e.stage = %s
  AND NOT EXISTS (SELECT 1 FROM ins)
ORDER BY created_at DESC, id DESC
LIMIT 1
"""

_PROJECT_SNAPSHOTS_SQL = """
WITH latest AS (
  SELECT DISTINCT ON (job_id, stage) job_id, stage, status
  FROM job_events
  WHERE job_id = ANY(%s)
  ORDER BY job_id, stage, created_at DESC, id DESC
)
INSERT INTO job_current_state (
  job_id, filter_status, extract_status, assess_status, apply_status, updated_at
)
SELECT
  job_id,
  max(status) FILTER (WHERE stage = 'filter'),
  max(status) FILTER (WHERE stage = 'extract'),
  max(status) FILTER (WHERE stage = 'assess'),
  max(status) FILTER (WHERE stage = 'apply'),
  now()
FROM latest
GROUP BY job_id
ON CONFLICT (job_id) DO UPDATE SET
  filter_status = EXCLUDED.filter_status,
  extract_status = EXCLUDED.extract_status,
  assess_status = EXCLUDED.assess_status,
  apply_status = EXCLUDED.apply_status,
  updated_at = now()
RETURNING job_id, filter_status, extract_status, assess_status, apply_status, updated_at
"""

_GET_JOB_SQL = """
SELECT
  j.id,
  j.raw_url,
  j.source,
  j.source_id,
  j.title,
  j.company,
  j.description,
  j.raw_payload,
  j.created_at,
  s.filter_status,
  s.extract_status,
  s.assess_status,
  s.apply_status
FROM jobs j
LEFT JOIN job_current_state s ON s.job_id = j.id
WHERE j.id = %s
LIMIT 1
"""

_LIST_JOBS_SQL = """
WITH params AS (
  SELECT
    %s::text AS ready_for_stage,
    %s::text AS filter_status,
    %s::text AS extract_status,
    %s::text AS assess_status,
    %s::text AS apply_status,
    %s::text AS source
)
SELECT
  j.id,
  j.raw_url,
  j.source,
  j.source_id,
  j.title,
  j.company,
  j.description,
  j.raw_payload,
  j.created_at,
  s.filter_status,
  s.extract_status,
  s.assess_status,
  s.apply_status
FROM jobs j
CROSS JOIN params p
LEFT JOIN job_current_state s ON s.job_id = j.id
WHERE
  CASE
    WHEN p.ready_for_stage = 'filter' THEN COALESCE(s.filter_status, 'pending') = 'pending'
    WHEN p.ready_for_stage = 'extract' THEN s.filter_status = 'passed' AND s.extract_status IS NULL
    WHEN p.ready_for_stage = 'assess' THEN s.extract_status = 'extracted' AND s.assess_status IS NULL
    WHEN p.ready_for_stage = 'apply' THEN s.assess_status = 'shortlisted' AND s.apply_status IS NULL
    ELSE (
      (p.filter_status IS NULL OR COALESCE(s.filter_status, 'pending') = p.filter_status)
      AND (p.extract_status IS NULL OR s.extract_status = p.extract_status)
      AND (p.assess_status IS NULL OR s.assess_status = p.assess_status)
      AND (p.apply_status IS NULL OR s.apply_status = p.apply_status)
      AND (
        p.filter_status IS NOT NULL OR p.extract_status IS NOT NULL
        OR p.assess_status IS NOT NULL OR p.apply_status IS NOT NULL
        OR COALESCE(s.filter_status, 'pending') = 'pending'
      )
    )
  END
  AND (p.source IS NULL OR j.source = p.source)
ORDER BY j.created_at ASC
LIMIT %s
"""


_LIST_JOB_EVENTS_SQL = """
SELECT id, job_id, stage, event_type, status, payload, created_at
FROM job_events
WHERE job_id = %s
  AND (%s::text IS NULL OR stage = %s::text)
ORDER BY created_at DESC, id DESC
"""

_JOB_EXISTS_SQL = """
SELECT 1 FROM jobs WHERE id = %s LIMIT 1
"""


def _row_to_job(row: dict[str, Any]) -> JobRecord:
    return JobRecord(
        id=row["id"],
        raw_url=row["raw_url"],
        source=row["source"],
        source_id=row["source_id"],
        title=row["title"],
        company=row["company"],
        description=row["description"],
        raw_payload=row["raw_payload"] or {},
        created_at=row["created_at"],
        filter_status=row["filter_status"],
        extract_status=row["extract_status"],
        assess_status=row["assess_status"],
        apply_status=row["apply_status"],
    )


def _row_to_event(row: dict[str, Any]) -> JobEventRecord:
    return JobEventRecord(
        id=row["id"],
        job_id=row["job_id"],
        stage=Stage(row["stage"]),
        event_type=row["event_type"],
        status=row["status"],
        payload=row["payload"] or {},
        created_at=row["created_at"],
    )


def _row_to_snapshot(row: dict[str, Any]) -> JobSnapshot:
    return JobSnapshot(
        job_id=row["job_id"],
        filter_status=row["filter_status"],
        extract_status=row["extract_status"],
        assess_status=row["assess_status"],
        apply_status=row["apply_status"],
        updated_at=row["updated_at"],
    )


class JobsRepository:
    """PostgreSQL repository for canonical jobs, append-only events, and snapshots."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def get_job(self, job_id: UUID) -> JobRecord:
        """Fetch a single job joined with its snapshot state, or raise NotFoundError."""
        async with self._db.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(_GET_JOB_SQL, (job_id,))
                row = await cur.fetchone()
        if row is None:
            raise NotFoundError(f"Job {job_id} not found", detail={"job_id": str(job_id)})
        return _row_to_job(row)

    async def list_jobs(self, query: JobQuery) -> list[JobRecord]:
        """List jobs filtered by stage readiness or explicit snapshot statuses."""
        params = (
            query.ready_for_stage.value if query.ready_for_stage is not None else None,
            query.filter_status,
            query.extract_status,
            query.assess_status,
            query.apply_status,
            query.source,
            query.limit,
        )
        async with self._db.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(_LIST_JOBS_SQL, params)
                rows = await cur.fetchall()
        return [_row_to_job(row) for row in rows]

    async def list_events(
        self, job_id: UUID, stage: Stage | None = None
    ) -> list[JobEventRecord]:
        """List persisted events for a job newest-first, optionally filtered by stage."""
        stage_val = stage.value if stage is not None else None
        async with self._db.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(_JOB_EXISTS_SQL, (job_id,))
                if await cur.fetchone() is None:
                    raise NotFoundError(
                        f"Job {job_id} not found", detail={"job_id": str(job_id)}
                    )
                await cur.execute(_LIST_JOB_EVENTS_SQL, (job_id, stage_val, stage_val))
                rows = await cur.fetchall()
        return [_row_to_event(row) for row in rows]

    async def record_intake(self, command: IntakeCommand) -> StageCommandResult:
        """Upsert a discovered job link and emit an idempotent pending filter event."""
        return (await self.record_intake_batch([command]))[0]

    async def record_intake_batch(
        self, commands: list[IntakeCommand]
    ) -> list[StageCommandResult]:
        """Atomically record a batch of discovered job links."""
        writes = [
            JobWrite(
                job_upsert=JobUpsert(
                    source=cmd.source,
                    source_id=cmd.source_id,
                    raw_url=cmd.raw_url,
                    title=cmd.title,
                    company=cmd.company,
                    description=None,
                    raw_payload={"intake": cmd.metadata},
                ),
                event=StageEventInput(
                    stage=Stage.FILTER,
                    event_type="status_change",
                    status=FilterStatus.PENDING.value,
                    only_if_missing_stage=True,
                    payload={"intake": cmd.metadata},
                ),
            )
            for cmd in commands
        ]
        return await self._execute_writes(writes)

    async def record_filter(self, command: FilterDecisionCommand) -> StageCommandResult:
        """Record a filter/dedupe decision with derived canonical filter_status."""
        return (await self.record_filter_batch([command]))[0]

    async def record_filter_batch(
        self, commands: list[FilterDecisionCommand]
    ) -> list[StageCommandResult]:
        """Atomically record a batch of filter/dedupe decisions."""
        writes = [
            JobWrite(
                job_id=cmd.job_id,
                event=StageEventInput(
                    stage=Stage.FILTER,
                    event_type="status_change",
                    status=cmd.derived_status.value,
                    payload=cmd.to_event_payload(),
                ),
            )
            for cmd in commands
        ]
        return await self._execute_writes(writes)

    async def record_extraction(self, command: ExtractionCommand) -> StageCommandResult:
        """Record an extraction outcome, patching jobs only when outcome is 'extracted'."""
        return (await self.record_extraction_batch([command]))[0]

    async def record_extraction_batch(
        self, commands: list[ExtractionCommand]
    ) -> list[StageCommandResult]:
        """Atomically record a batch of extraction outcomes."""
        writes: list[JobWrite] = []
        for cmd in commands:
            if cmd.outcome == ExtractOutcome.EXTRACTED:
                writes.append(
                    JobWrite(
                        job_id=cmd.job_id,
                        job_patch=JobPatch(
                            title=cmd.title,
                            company=cmd.company,
                            description=cmd.description,
                            raw_payload_patch=cmd.raw_payload_patch,
                        ),
                        event=StageEventInput(
                            stage=Stage.EXTRACT,
                            event_type="status_change",
                            status=cmd.outcome.value,
                            payload={},
                        ),
                    )
                )
            else:
                writes.append(
                    JobWrite(
                        job_id=cmd.job_id,
                        event=StageEventInput(
                            stage=Stage.EXTRACT,
                            event_type="status_change",
                            status=cmd.outcome.value,
                            payload={
                                "reason": cmd.reason,
                                "error": cmd.error,
                                "request_id": cmd.request_id,
                            },
                        ),
                    )
                )
        return await self._execute_writes(writes)

    async def record_assessment(self, command: AssessmentCommand) -> StageCommandResult:
        """Record an assessment result or incomplete marker."""
        return (await self.record_assessment_batch([command]))[0]

    async def record_assessment_batch(
        self, commands: list[AssessmentCommand]
    ) -> list[StageCommandResult]:
        """Atomically record a batch of assessments."""
        writes = [
            JobWrite(
                job_id=cmd.job_id,
                event=StageEventInput(
                    stage=Stage.ASSESS,
                    event_type="status_change",
                    status=cmd.recommended_status.value,
                    payload=cmd.to_event_payload(),
                ),
            )
            for cmd in commands
        ]
        return await self._execute_writes(writes)

    async def record_application_draft(
        self, command: ApplicationDraftCommand
    ) -> StageCommandResult:
        """Record a draft application form prefill."""
        return (await self.record_application_draft_batch([command]))[0]

    async def record_application_draft_batch(
        self, commands: list[ApplicationDraftCommand]
    ) -> list[StageCommandResult]:
        """Atomically record a batch of draft application form prefills."""
        writes = [
            JobWrite(
                job_id=cmd.job_id,
                event=StageEventInput(
                    stage=Stage.APPLY,
                    event_type="status_change",
                    status="draft",
                    payload={"form_prefill": cmd.form_prefill},
                ),
            )
            for cmd in commands
        ]
        return await self._execute_writes(writes)

    async def _execute_writes(self, writes: list[JobWrite]) -> list[StageCommandResult]:
        """Atomically persist a batch of internal job writes and events in one transaction."""
        if not writes:
            return []

        async with self._db.transaction() as conn:
            staged_events: list[tuple[UUID, JobEventRecord]] = []
            for write in writes:
                job_id = await self._resolve_job_id(conn, write)
                event = await self._insert_event(conn, job_id, write.event)
                staged_events.append((job_id, event))

            unique_job_ids = list(dict.fromkeys(job_id for job_id, _ in staged_events))
            snapshots = await self._project_snapshots(conn, unique_job_ids)

        return [
            StageCommandResult(
                job_id=job_id,
                event=event,
                snapshot=snapshots[job_id],
            )
            for job_id, event in staged_events
        ]

    async def _resolve_job_id(
        self, conn: AsyncConnection[dict[str, Any]], write: JobWrite
    ) -> UUID:
        if write.job_upsert is not None:
            return await self._upsert_job(conn, write.job_upsert)
        assert write.job_id is not None
        if write.job_patch is not None:
            return await self._patch_job(conn, write.job_id, write.job_patch)
        return write.job_id

    async def _upsert_job(
        self, conn: AsyncConnection[dict[str, Any]], upsert: JobUpsert
    ) -> UUID:
        async with conn.cursor() as cur:
            await cur.execute(
                _UPSERT_JOB_SQL,
                (
                    upsert.raw_url,
                    upsert.source,
                    upsert.source_id,
                    upsert.title,
                    upsert.company,
                    upsert.description,
                    Jsonb(upsert.raw_payload),
                ),
            )
            row = await cur.fetchone()
        assert row is not None
        return row["id"]

    async def _patch_job(
        self, conn: AsyncConnection[dict[str, Any]], job_id: UUID, patch: JobPatch
    ) -> UUID:
        async with conn.cursor() as cur:
            await cur.execute(
                _PATCH_JOB_SQL,
                (
                    patch.title,
                    patch.company,
                    patch.description,
                    Jsonb(patch.raw_payload_patch),
                    job_id,
                ),
            )
            row = await cur.fetchone()
        if row is None:
            raise NotFoundError(f"Job {job_id} not found", detail={"job_id": str(job_id)})
        return row["id"]

    async def _insert_event(
        self,
        conn: AsyncConnection[dict[str, Any]],
        job_id: UUID,
        event: StageEventInput,
    ) -> JobEventRecord:
        stage = event.stage.value
        payload = Jsonb(event.payload)
        try:
            async with conn.cursor() as cur:
                if event.only_if_missing_stage:
                    await cur.execute(
                        _INSERT_EVENT_IF_MISSING_SQL,
                        (
                            job_id,
                            stage,
                            event.event_type,
                            event.status,
                            payload,
                            job_id,
                            stage,
                            job_id,
                            stage,
                        ),
                    )
                else:
                    await cur.execute(
                        _INSERT_EVENT_SQL,
                        (job_id, stage, event.event_type, event.status, payload),
                    )
                row = await cur.fetchone()
        except ForeignKeyViolation as exc:
            raise NotFoundError(
                f"Job {job_id} not found", detail={"job_id": str(job_id)}
            ) from exc
        assert row is not None
        return _row_to_event(row)

    async def _project_snapshots(
        self, conn: AsyncConnection[dict[str, Any]], job_ids: list[UUID]
    ) -> dict[UUID, JobSnapshot]:
        async with conn.cursor() as cur:
            await cur.execute(_PROJECT_SNAPSHOTS_SQL, (job_ids,))
            rows = await cur.fetchall()
        return {row["job_id"]: _row_to_snapshot(row) for row in rows}
