from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from api.deps import get_jobs_repo
from core.exceptions import NotFoundError
from domain.models import (
    CommitStageCommand,
    CommitStageResult,
    JobEventRecord,
    JobQuery,
    JobRecord,
    JobSnapshot,
    Stage,
)
from main import app


class _FakeJobsRepo:
    def __init__(self) -> None:
        self.last_query: JobQuery | None = None
        self.jobs: dict[UUID, JobRecord] = {}

    async def list_jobs(self, query: JobQuery) -> list[JobRecord]:
        self.last_query = query
        return list(self.jobs.values())

    async def get_job(self, job_id: UUID) -> JobRecord:
        if job_id not in self.jobs:
            raise NotFoundError(f"Job {job_id} not found")
        return self.jobs[job_id]

    async def commit_stage(self, command: CommitStageCommand) -> CommitStageResult:
        return (await self.commit_stage_batch([command]))[0]

    async def commit_stage_batch(
        self, commands: list[CommitStageCommand]
    ) -> list[CommitStageResult]:
        now = datetime.now(UTC)
        out: list[CommitStageResult] = []
        for cmd in commands:
            jid = cmd.job_id or uuid4()
            out.append(
                CommitStageResult(
                    job_id=jid,
                    event=JobEventRecord(
                        id=uuid4(),
                        job_id=jid,
                        stage=cmd.event.stage,
                        event_type=cmd.event.event_type,
                        status=cmd.event.status,
                        payload=cmd.event.payload,
                        created_at=now,
                    ),
                    snapshot=JobSnapshot(
                        job_id=jid,
                        filter_status="passed",
                        extract_status="extracted" if cmd.event.stage == Stage.EXTRACT else None,
                        assess_status=None,
                        apply_status=None,
                        updated_at=now,
                    ),
                )
            )
        return out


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


def test_commit_stage_and_batch_endpoints():
    repo = _FakeJobsRepo()
    j1, j2 = uuid4(), uuid4()
    app.dependency_overrides[get_jobs_repo] = lambda: repo
    try:
        client = TestClient(app)

        single = client.post(
            "/jobs/commit-stage",
            json={
                "job_upsert": {
                    "source": "gmail",
                    "source_id": "msg:0",
                    "raw_url": "https://example.com/jobs/1",
                    "title": "Engineer",
                },
                "event": {
                    "stage": "filter",
                    "status": "pending",
                    "only_if_missing_stage": True,
                },
            },
        )
        assert single.status_code == 200
        assert single.json()["event"]["stage"] == "filter"

        batch = client.post(
            "/jobs/commit-stage/batch",
            json={
                "items": [
                    {
                        "job_id": str(j1),
                        "job_patch": {"description": "Desc 1"},
                        "event": {"stage": "extract", "status": "extracted"},
                    },
                    {
                        "job_id": str(j2),
                        "job_patch": {"description": "Desc 2"},
                        "event": {"stage": "extract", "status": "extracted"},
                    },
                ]
            },
        )
        assert batch.status_code == 200
        results = batch.json()["results"]
        assert [r["job_id"] for r in results] == [str(j1), str(j2)]
        assert all(r["snapshot"]["extract_status"] == "extracted" for r in results)
    finally:
        app.dependency_overrides.clear()


def test_commit_stage_validation_rejects_missing_job_id_and_conflict():
    repo = _FakeJobsRepo()
    app.dependency_overrides[get_jobs_repo] = lambda: repo
    try:
        client = TestClient(app)

        missing_id = client.post(
            "/jobs/commit-stage",
            json={"event": {"stage": "filter", "status": "passed"}},
        )
        assert missing_id.status_code == 422
        assert missing_id.json()["error"]["type"] == "ValidationInputError"

        both_targets = client.post(
            "/jobs/commit-stage",
            json={
                "job_id": str(uuid4()),
                "job_upsert": {"source": "gmail", "raw_url": "https://example.com/1"},
                "job_patch": {"title": "X"},
                "event": {"stage": "extract", "status": "extracted"},
            },
        )
        assert both_targets.status_code == 422
        assert both_targets.json()["error"]["type"] == "ValidationInputError"
    finally:
        app.dependency_overrides.clear()
