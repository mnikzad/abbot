from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from api.deps import get_jobs_repo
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
    JobQuery,
    JobRecord,
    JobSnapshot,
    Stage,
    StageCommandResult,
)
from main import app


class _FakeJobsRepo:
    def __init__(self) -> None:
        self.last_query: JobQuery | None = None
        self.last_events_call: tuple[UUID, Stage | None] | None = None
        self.jobs: dict[UUID, JobRecord] = {}
        self.events: dict[UUID, list[JobEventRecord]] = {}

    async def list_jobs(self, query: JobQuery) -> list[JobRecord]:
        self.last_query = query
        return list(self.jobs.values())

    async def get_job(self, job_id: UUID) -> JobRecord:
        if job_id not in self.jobs:
            raise NotFoundError(f"Job {job_id} not found")
        return self.jobs[job_id]

    async def list_events(
        self, job_id: UUID, stage: Stage | None = None
    ) -> list[JobEventRecord]:
        self.last_events_call = (job_id, stage)
        if job_id not in self.jobs:
            raise NotFoundError(f"Job {job_id} not found")
        items = self.events.get(job_id, [])
        if stage is not None:
            return [e for e in items if e.stage == stage]
        return list(items)

    def _result(
        self, job_id: UUID, stage: Stage, status: str, payload: dict
    ) -> StageCommandResult:
        now = datetime.now(UTC)
        return StageCommandResult(
            job_id=job_id,
            event=JobEventRecord(
                id=uuid4(),
                job_id=job_id,
                stage=stage,
                event_type="status_change",
                status=status,
                payload=payload,
                created_at=now,
            ),
            snapshot=JobSnapshot(
                job_id=job_id,
                filter_status=status if stage == Stage.FILTER else "passed",
                extract_status=status if stage == Stage.EXTRACT else None,
                assess_status=status if stage == Stage.ASSESS else None,
                apply_status=status if stage == Stage.APPLY else None,
                updated_at=now,
            ),
        )

    async def record_intake(self, command: IntakeCommand) -> StageCommandResult:
        return (await self.record_intake_batch([command]))[0]

    async def record_intake_batch(
        self, commands: list[IntakeCommand]
    ) -> list[StageCommandResult]:
        return [
            self._result(uuid4(), Stage.FILTER, FilterStatus.PENDING.value, {"intake": c.metadata})
            for c in commands
        ]

    async def record_filter(self, command: FilterDecisionCommand) -> StageCommandResult:
        return (await self.record_filter_batch([command]))[0]

    async def record_filter_batch(
        self, commands: list[FilterDecisionCommand]
    ) -> list[StageCommandResult]:
        return [
            self._result(c.job_id, Stage.FILTER, c.derived_status.value, c.to_event_payload())
            for c in commands
        ]

    async def record_extraction(self, command: ExtractionCommand) -> StageCommandResult:
        return (await self.record_extraction_batch([command]))[0]

    async def record_extraction_batch(
        self, commands: list[ExtractionCommand]
    ) -> list[StageCommandResult]:
        return [
            self._result(
                c.job_id,
                Stage.EXTRACT,
                c.outcome.value,
                {} if c.outcome == ExtractOutcome.EXTRACTED else {"reason": c.reason, "error": c.error, "request_id": c.request_id},
            )
            for c in commands
        ]

    async def record_assessment(self, command: AssessmentCommand) -> StageCommandResult:
        return (await self.record_assessment_batch([command]))[0]

    async def record_assessment_batch(
        self, commands: list[AssessmentCommand]
    ) -> list[StageCommandResult]:
        return [
            self._result(c.job_id, Stage.ASSESS, c.recommended_status.value, c.to_event_payload())
            for c in commands
        ]

    async def record_application_draft(
        self, command: ApplicationDraftCommand
    ) -> StageCommandResult:
        return (await self.record_application_draft_batch([command]))[0]

    async def record_application_draft_batch(
        self, commands: list[ApplicationDraftCommand]
    ) -> list[StageCommandResult]:
        return [
            self._result(c.job_id, Stage.APPLY, "draft", {"form_prefill": c.form_prefill})
            for c in commands
        ]


def test_list_and_get_jobs_endpoints():
    repo = _FakeJobsRepo()
    jid = uuid4()
    repo.jobs[jid] = JobRecord(
        id=jid,
        raw_url="https://example.com/jobs/1",
        source="gmail",
        source_id="m:0",
        title="Backend Engineer",
        company="Acme",
        description="Python & Postgres",
        raw_payload={"intake": {"provider": "linkedin_job_alert"}},
        created_at=datetime.now(UTC),
        filter_status="passed",
        extract_status="extracted",
    )

    app.dependency_overrides[get_jobs_repo] = lambda: repo
    try:
        client = TestClient(app)

        list_resp = client.get("/jobs?ready_for_stage=assess&source=gmail&limit=10")
        assert list_resp.status_code == 200
        assert list_resp.json()["count"] == 1
        assert repo.last_query == JobQuery(
            ready_for_stage=Stage.ASSESS,
            source="gmail",
            limit=10,
        )

        get_resp = client.get(f"/jobs/{jid}")
        assert get_resp.status_code == 200
        assert get_resp.json()["title"] == "Backend Engineer"

        missing_resp = client.get(f"/jobs/{uuid4()}")
        assert missing_resp.status_code == 404
        assert missing_resp.json()["error"]["type"] == "NotFoundError"
    finally:
        app.dependency_overrides.clear()


def test_list_job_events_endpoint():
    repo = _FakeJobsRepo()
    jid = uuid4()
    now = datetime.now(UTC)
    repo.jobs[jid] = JobRecord(
        id=jid,
        raw_url="https://example.com/jobs/1",
        source="gmail",
        source_id="m:0",
        title="Backend Engineer",
        company="Acme",
        description="Python & Postgres",
        raw_payload={},
        created_at=now,
    )
    repo.events[jid] = [
        JobEventRecord(
            id=uuid4(),
            job_id=jid,
            stage=Stage.ASSESS,
            event_type="status_change",
            status="shortlisted",
            payload={"score": 88, "provenance": {"model": "models/gemini-3.1-flash-lite"}},
            created_at=now,
        ),
        JobEventRecord(
            id=uuid4(),
            job_id=jid,
            stage=Stage.EXTRACT,
            event_type="status_change",
            status="extracted",
            payload={},
            created_at=now,
        ),
    ]

    app.dependency_overrides[get_jobs_repo] = lambda: repo
    try:
        client = TestClient(app)

        all_events = client.get(f"/jobs/{jid}/events")
        assert all_events.status_code == 200
        assert len(all_events.json()) == 2
        assert repo.last_events_call == (jid, None)

        assess_events = client.get(f"/jobs/{jid}/events?stage=assess")
        assert assess_events.status_code == 200
        body = assess_events.json()
        assert len(body) == 1
        assert body[0]["stage"] == "assess"
        assert body[0]["payload"]["score"] == 88
        assert repo.last_events_call == (jid, Stage.ASSESS)

        bad_stage = client.get(f"/jobs/{jid}/events?stage=unknown")
        assert bad_stage.status_code == 422

        missing_job = client.get(f"/jobs/{uuid4()}/events")
        assert missing_job.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_domain_command_endpoints_happy_paths():
    repo = _FakeJobsRepo()
    jid = uuid4()
    app.dependency_overrides[get_jobs_repo] = lambda: repo
    try:
        client = TestClient(app)

        intake = client.post(
            "/jobs/intake/batch",
            json={
                "items": [
                    {
                        "source": "gmail",
                        "source_id": "msg:0",
                        "raw_url": "https://example.com/jobs/1",
                        "title": "Python Engineer",
                        "metadata": {"provider": "linkedin_job_alert"},
                    }
                ]
            },
        )
        assert intake.status_code == 200
        assert intake.json()["results"][0]["event"]["status"] == "pending"

        flt = client.post(
            "/jobs/filter/batch",
            json={
                "items": [
                    {
                        "job_id": str(jid),
                        "passed": False,
                        "duplicate": True,
                        "reason": "hard_reject_stack",
                        "rule_label": "Hard reject stack",
                        "evidence": "Matched '.net'",
                        "profile_version": 3,
                    },
                    {
                        "job_id": str(jid),
                        "passed": True,
                        "duplicate": True,
                        "canonical_url": "https://example.com/jobs/1",
                        "dedupe_reason": "duplicate_in_batch",
                        "reason": "email_snippet_ok",
                    },
                ]
            },
        )
        assert flt.status_code == 200
        assert [r["event"]["status"] for r in flt.json()["results"]] == ["rejected", "duplicate"]

        ext = client.post(
            "/jobs/extraction/batch",
            json={
                "items": [
                    {
                        "job_id": str(jid),
                        "outcome": "extracted",
                        "title": "Python Engineer",
                        "company": "Acme",
                        "description": "Full role description",
                    },
                    {
                        "job_id": str(jid),
                        "outcome": "unavailable",
                        "reason": "job_closed",
                    },
                ]
            },
        )
        assert ext.status_code == 200
        assert [r["event"]["status"] for r in ext.json()["results"]] == ["extracted", "unavailable"]

        assess = client.post(
            "/jobs/assessment/batch",
            json={
                "items": [
                    {
                        "job_id": str(jid),
                        "recommended_status": "shortlisted",
                        "score": 88.5,
                        "confidence": "high",
                        "method": "llm_rubric",
                        "criteria_results": [
                            {
                                "id": "tech_stack_fit",
                                "label": "Tech Stack Fit",
                                "weight": 50,
                                "verdict": "met",
                                "score": 90,
                                "evidence": "Strong Python.",
                            }
                        ],
                        "knockout_results": [
                            {
                                "id": "non_latin_title",
                                "label": "Non-Latin",
                                "verdict": "met",
                                "passed": True,
                                "evidence": "Passed deterministic gate.",
                                "matched_deterministically": True,
                            }
                        ],
                        "highlights": ["Strong stack match"],
                        "red_flags": [],
                        "open_questions": [],
                        "provenance": {
                            "profile_version": 3,
                            "rules_version": 3,
                            "model": "models/gemini-3.1-flash-lite",
                            "prompt_version": "assessor_n8n_v1",
                            "fact_source": "extracted_page",
                            "assessed_at": "2026-12-19T14:00:00Z",
                        },
                    },
                    {
                        "job_id": str(jid),
                        "recommended_status": "incomplete",
                        "score": None,
                        "reason": "no_usable_job_text",
                        "open_questions": ["Missing text."],
                    },
                ]
            },
        )
        assert assess.status_code == 200
        assert [r["event"]["status"] for r in assess.json()["results"]] == ["shortlisted", "incomplete"]

        draft = client.post(
            "/jobs/application-draft/batch",
            json={
                "items": [
                    {
                        "job_id": str(jid),
                        "form_prefill": {"version": "stub_v1", "fields": []},
                    }
                ]
            },
        )
        assert draft.status_code == 200
        assert draft.json()["results"][0]["event"]["status"] == "draft"

        single_flt = client.post(
            f"/jobs/{jid}/filter",
            json={"passed": True, "reason": "email_snippet_ok"},
        )
        assert single_flt.status_code == 200
        assert single_flt.json()["event"]["status"] == "passed"
    finally:
        app.dependency_overrides.clear()


def test_domain_command_validation_rejects_invalid_payloads():
    repo = _FakeJobsRepo()
    jid = uuid4()
    app.dependency_overrides[get_jobs_repo] = lambda: repo
    try:
        client = TestClient(app)

        bad_score = client.post(
            "/jobs/assessment/batch",
            json={
                "items": [
                    {
                        "job_id": str(jid),
                        "recommended_status": "shortlisted",
                        "score": 150,
                        "confidence": "high",
                        "method": "llm_rubric",
                    }
                ]
            },
        )
        assert bad_score.status_code == 422

        bad_status = client.post(
            "/jobs/assessment/batch",
            json={
                "items": [
                    {
                        "job_id": str(jid),
                        "recommended_status": "rejected",
                        "score": 10,
                        "confidence": "high",
                        "method": "llm_rubric",
                    }
                ]
            },
        )
        assert bad_status.status_code == 422

        blank_desc = client.post(
            f"/jobs/{jid}/extraction",
            json={"outcome": "extracted", "description": "   "},
        )
        assert blank_desc.status_code == 422

        incomplete_with_score = client.post(
            f"/jobs/{jid}/assessment",
            json={
                "recommended_status": "incomplete",
                "score": 50,
                "reason": "no_usable_job_text",
            },
        )
        assert incomplete_with_score.status_code == 422
    finally:
        app.dependency_overrides.clear()
