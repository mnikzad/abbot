from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from domain.models import (
    AssessmentProfileRecord,
    CommitStageCommand,
    CommitStageResult,
    JobEventRecord,
    JobPatch,
    JobRecord,
    JobSnapshot,
    JobUpsert,
    Stage,
    StageEventInput,
)


class JobUpsertSchema(BaseModel):
    """Canonical job upsert fields keyed by (source, raw_url)."""

    source: str = Field(min_length=1)
    raw_url: str = Field(min_length=1)
    source_id: str | None = None
    title: str | None = None
    company: str | None = None
    description: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class JobPatchSchema(BaseModel):
    """Partial canonical job fields patched during downstream enrichment."""

    title: str | None = None
    company: str | None = None
    description: str | None = None
    raw_payload_patch: dict[str, Any] = Field(default_factory=dict)


class StageEventSchema(BaseModel):
    """Stage transition event appended to job_events."""

    stage: Stage
    status: str = Field(min_length=1)
    event_type: str = Field(default="status_change", min_length=1)
    only_if_missing_stage: bool = False
    payload: dict[str, Any] = Field(default_factory=dict)


class CommitStageRequest(BaseModel):
    """Request body for committing one stage transition."""

    job_id: UUID | None = None
    job_upsert: JobUpsertSchema | None = None
    job_patch: JobPatchSchema | None = None
    event: StageEventSchema

    @model_validator(mode="after")
    def _validate_target(self) -> CommitStageRequest:
        if self.job_upsert is not None and self.job_patch is not None:
            raise ValueError("job_upsert and job_patch cannot both be provided")
        if self.job_upsert is None and self.job_id is None:
            raise ValueError("job_id is required unless job_upsert is provided")
        return self

    def to_domain(self) -> CommitStageCommand:
        upsert = (
            JobUpsert(
                source=self.job_upsert.source,
                raw_url=self.job_upsert.raw_url,
                source_id=self.job_upsert.source_id,
                title=self.job_upsert.title,
                company=self.job_upsert.company,
                description=self.job_upsert.description,
                raw_payload=self.job_upsert.raw_payload,
            )
            if self.job_upsert is not None
            else None
        )
        patch = (
            JobPatch(
                title=self.job_patch.title,
                company=self.job_patch.company,
                description=self.job_patch.description,
                raw_payload_patch=self.job_patch.raw_payload_patch,
            )
            if self.job_patch is not None
            else None
        )
        return CommitStageCommand(
            job_id=self.job_id,
            job_upsert=upsert,
            job_patch=patch,
            event=StageEventInput(
                stage=self.event.stage,
                status=self.event.status,
                event_type=self.event.event_type,
                only_if_missing_stage=self.event.only_if_missing_stage,
                payload=self.event.payload,
            ),
        )


class BatchCommitStageRequest(BaseModel):
    """Request body for committing multiple stage transitions in one transaction."""

    items: list[CommitStageRequest]


class JobSnapshotResponse(BaseModel):
    """Projected read-model state from job_current_state."""

    job_id: UUID
    filter_status: str | None = None
    extract_status: str | None = None
    assess_status: str | None = None
    apply_status: str | None = None
    updated_at: datetime | None = None

    @classmethod
    def from_domain(cls, snap: JobSnapshot) -> JobSnapshotResponse:
        return cls(
            job_id=snap.job_id,
            filter_status=snap.filter_status,
            extract_status=snap.extract_status,
            assess_status=snap.assess_status,
            apply_status=snap.apply_status,
            updated_at=snap.updated_at,
        )


class JobEventResponse(BaseModel):
    """Persisted event response."""

    id: UUID
    job_id: UUID
    stage: Stage
    event_type: str
    status: str
    payload: dict[str, Any]
    created_at: datetime

    @classmethod
    def from_domain(cls, event: JobEventRecord) -> JobEventResponse:
        return cls(
            id=event.id,
            job_id=event.job_id,
            stage=event.stage,
            event_type=event.event_type,
            status=event.status,
            payload=event.payload,
            created_at=event.created_at,
        )


class CommitStageResponse(BaseModel):
    """Outcome of a single commit_stage transition."""

    job_id: UUID
    event: JobEventResponse
    snapshot: JobSnapshotResponse

    @classmethod
    def from_domain(cls, result: CommitStageResult) -> CommitStageResponse:
        return cls(
            job_id=result.job_id,
            event=JobEventResponse.from_domain(result.event),
            snapshot=JobSnapshotResponse.from_domain(result.snapshot),
        )


class BatchCommitStageResponse(BaseModel):
    """Outcome of a batch commit_stage transaction."""

    results: list[CommitStageResponse]


class JobResponse(BaseModel):
    """Canonical job joined with current stage statuses."""

    id: UUID
    raw_url: str
    source: str
    source_id: str | None = None
    title: str | None = None
    company: str | None = None
    description: str | None = None
    raw_payload: dict[str, Any]
    created_at: datetime
    filter_status: str | None = None
    extract_status: str | None = None
    assess_status: str | None = None
    apply_status: str | None = None

    @classmethod
    def from_domain(cls, job: JobRecord) -> JobResponse:
        return cls(
            id=job.id,
            raw_url=job.raw_url,
            source=job.source,
            source_id=job.source_id,
            title=job.title,
            company=job.company,
            description=job.description,
            raw_payload=job.raw_payload,
            created_at=job.created_at,
            filter_status=job.filter_status,
            extract_status=job.extract_status,
            assess_status=job.assess_status,
            apply_status=job.apply_status,
        )


class JobListResponse(BaseModel):
    """List of jobs matching a snapshot query."""

    items: list[JobResponse]
    count: int


class AssessmentProfileResponse(BaseModel):
    """Active assessment profile response."""

    id: UUID
    name: str
    is_active: bool
    version: int
    profile: dict[str, Any]
    rules: dict[str, Any]
    thresholds: dict[str, Any]
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, record: AssessmentProfileRecord) -> AssessmentProfileResponse:
        return cls(
            id=record.id,
            name=record.name,
            is_active=record.is_active,
            version=record.version,
            profile=record.profile,
            rules=record.rules,
            thresholds=record.thresholds,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )


class HealthResponse(BaseModel):
    """Service readiness payload."""

    status: str
    database: str
