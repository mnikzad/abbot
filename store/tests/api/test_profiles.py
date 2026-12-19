from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient

from api.deps import get_profiles_repo
from core.exceptions import NotFoundError
from domain.models import AssessmentProfileRecord
from main import app


class _FakeProfilesRepo:
    def __init__(self, profile: AssessmentProfileRecord | None) -> None:
        self._profile = profile

    async def get_active_profile(self) -> AssessmentProfileRecord:
        if self._profile is None:
            raise NotFoundError("No active assessment profile found")
        return self._profile


def test_get_active_assessment_profile_ok():
    now = datetime.now(UTC)
    pid = uuid4()
    record = AssessmentProfileRecord(
        id=pid,
        name="default",
        is_active=True,
        version=1,
        profile={"summary": "Engineer"},
        rules={"criteria": []},
        thresholds={"shortlisted_min_score": 75},
        created_at=now,
        updated_at=now,
    )
    app.dependency_overrides[get_profiles_repo] = lambda: _FakeProfilesRepo(record)
    try:
        client = TestClient(app)
        resp = client.get("/assessment-profiles/active")
        assert resp.status_code == 200
        assert resp.json()["id"] == str(pid)
        assert resp.json()["name"] == "default"
    finally:
        app.dependency_overrides.clear()


def test_get_active_assessment_profile_404():
    app.dependency_overrides[get_profiles_repo] = lambda: _FakeProfilesRepo(None)
    try:
        client = TestClient(app)
        resp = client.get("/assessment-profiles/active")
        assert resp.status_code == 404
        assert resp.json()["error"]["type"] == "NotFoundError"
    finally:
        app.dependency_overrides.clear()
