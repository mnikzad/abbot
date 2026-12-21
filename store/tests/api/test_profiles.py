from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from api.deps import get_profiles_repo
from core.exceptions import ConflictError, NotFoundError
from domain.models import AssessmentProfileRecord, UpdateAssessmentProfileCommand
from main import app

_VALID_PROFILE: dict[str, Any] = {
    "summary": "Senior Backend Engineer focused on Python and distributed systems.",
    "target_roles": ["Senior Backend Engineer", "Platform Engineer"],
    "core_stack": ["Python", "PostgreSQL", "Docker"],
    "languages": ["English"],
    "location_preferences": ["Remote", "EU"],
    "work_authorization": "Authorized to work in EU",
    "notes": "Familiar with TypeScript and n8n.",
}


def _make_record(**overrides: Any) -> AssessmentProfileRecord:
    now = datetime.now(UTC)
    defaults: dict[str, Any] = {
        "id": uuid4(),
        "name": "default",
        "is_active": True,
        "version": 1,
        "profile": {"summary": "Engineer"},
        "rules": {"criteria": [{"id": "role_alignment"}]},
        "thresholds": {"shortlisted_min_score": 75, "maybe_min_score": 50},
        "created_at": now,
        "updated_at": now,
    }
    defaults.update(overrides)
    return AssessmentProfileRecord(**defaults)


class _FakeProfilesRepo:
    def __init__(self, profile: AssessmentProfileRecord | None) -> None:
        self._profile = profile
        self.last_command: UpdateAssessmentProfileCommand | None = None

    async def get_active_profile(self) -> AssessmentProfileRecord:
        if self._profile is None:
            raise NotFoundError("No active assessment profile found")
        return self._profile

    async def update_active_profile(
        self, command: UpdateAssessmentProfileCommand
    ) -> AssessmentProfileRecord:
        self.last_command = command
        if self._profile is None:
            raise NotFoundError("No active assessment profile found")
        if (
            command.expected_version is not None
            and command.expected_version != self._profile.version
        ):
            raise ConflictError(
                f"Active assessment profile version mismatch: expected {command.expected_version}, "
                f"current {self._profile.version}",
                detail={
                    "expected_version": command.expected_version,
                    "current_version": self._profile.version,
                },
            )
        updated = AssessmentProfileRecord(
            id=self._profile.id,
            name=self._profile.name,
            is_active=True,
            version=self._profile.version + 1,
            profile=command.profile,
            rules=self._profile.rules if command.rules is None else command.rules,
            thresholds=(
                self._profile.thresholds
                if command.thresholds is None
                else command.thresholds
            ),
            created_at=self._profile.created_at,
            updated_at=datetime.now(UTC),
        )
        self._profile = updated
        return updated


def test_get_active_assessment_profile_ok():
    record = _make_record(rules={"criteria": []}, thresholds={"shortlisted_min_score": 75})
    app.dependency_overrides[get_profiles_repo] = lambda: _FakeProfilesRepo(record)
    try:
        client = TestClient(app)
        resp = client.get("/assessment-profiles/active")
        assert resp.status_code == 200
        assert resp.json()["id"] == str(record.id)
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


def test_put_active_profile_only_preserves_rules_and_thresholds():
    record = _make_record(version=2)
    repo = _FakeProfilesRepo(record)
    app.dependency_overrides[get_profiles_repo] = lambda: repo
    try:
        client = TestClient(app)
        payload = {"profile": {**_VALID_PROFILE, "summary": "  Updated summary  "}}
        resp = client.put("/assessment-profiles/active", json=payload)
        assert resp.status_code == 200
        body = resp.json()
        assert body["version"] == 3
        assert body["profile"]["summary"] == "Updated summary"
        assert body["rules"] == record.rules
        assert body["thresholds"] == record.thresholds
        assert repo.last_command is not None
        assert repo.last_command.rules is None
        assert repo.last_command.thresholds is None
        assert repo.last_command.expected_version is None
    finally:
        app.dependency_overrides.clear()


def test_put_active_profile_replaces_rules_and_thresholds():
    record = _make_record(version=1)
    repo = _FakeProfilesRepo(record)
    app.dependency_overrides[get_profiles_repo] = lambda: repo
    new_rules = {"knockout_rules": [], "criteria": [{"id": "stack", "weight": 1.0}]}
    new_thresholds = {"shortlisted_min_score": 80, "maybe_min_score": 55}
    try:
        client = TestClient(app)
        resp = client.put(
            "/assessment-profiles/active",
            json={
                "profile": _VALID_PROFILE,
                "rules": new_rules,
                "thresholds": new_thresholds,
                "expected_version": 1,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["version"] == 2
        assert body["profile"] == _VALID_PROFILE
        assert body["rules"] == new_rules
        assert body["thresholds"] == new_thresholds
    finally:
        app.dependency_overrides.clear()


def test_put_active_profile_version_conflict_returns_409():
    record = _make_record(version=4)
    app.dependency_overrides[get_profiles_repo] = lambda: _FakeProfilesRepo(record)
    try:
        client = TestClient(app)
        resp = client.put(
            "/assessment-profiles/active",
            json={"profile": _VALID_PROFILE, "expected_version": 3},
        )
        assert resp.status_code == 409
        error = resp.json()["error"]
        assert error["type"] == "ConflictError"
        assert error["detail"] == {"expected_version": 3, "current_version": 4}
    finally:
        app.dependency_overrides.clear()


def test_put_active_profile_no_active_returns_404():
    app.dependency_overrides[get_profiles_repo] = lambda: _FakeProfilesRepo(None)
    try:
        client = TestClient(app)
        resp = client.put(
            "/assessment-profiles/active",
            json={"profile": _VALID_PROFILE},
        )
        assert resp.status_code == 404
        assert resp.json()["error"]["type"] == "NotFoundError"
    finally:
        app.dependency_overrides.clear()


def test_put_active_profile_validation_errors_return_422():
    record = _make_record(version=1)
    app.dependency_overrides[get_profiles_repo] = lambda: _FakeProfilesRepo(record)
    try:
        client = TestClient(app)

        # Missing profile
        resp = client.put("/assessment-profiles/active", json={})
        assert resp.status_code == 422
        assert resp.json()["error"]["type"] == "ValidationInputError"

        # Blank summary
        resp = client.put(
            "/assessment-profiles/active",
            json={"profile": {**_VALID_PROFILE, "summary": "   "}},
        )
        assert resp.status_code == 422

        # Invalid expected_version (< 1)
        resp = client.put(
            "/assessment-profiles/active",
            json={"profile": _VALID_PROFILE, "expected_version": 0},
        )
        assert resp.status_code == 422

        # Extra unexpected key in profile
        resp = client.put(
            "/assessment-profiles/active",
            json={"profile": {**_VALID_PROFILE, "unexpected": "nope"}},
        )
        assert resp.status_code == 422
    finally:
        app.dependency_overrides.clear()
