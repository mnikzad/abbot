from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class Stage(StrEnum):
    """Canonical pipeline stages matching job_events.stage CHECK constraint."""

    FILTER = "filter"
    EXTRACT = "extract"
    ASSESS = "assess"
    APPLY = "apply"


@dataclass(frozen=True, slots=True)
class JobUpsert:
    """Data required to insert or update a canonical job record by (source, raw_url)."""

    source: str
    raw_url: str
    source_id: str | None = None
    title: str | None = None
    company: str | None = None
    description: str | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class JobPatch:
    """Partial canonical job fields applied after downstream enrichment (e.g., extraction)."""

    title: str | None = None
    company: str | None = None
    description: str | None = None
    raw_payload_patch: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class StageEventInput:
    """Stage transition event appended to job_events."""

    stage: Stage
    status: str
    event_type: str = "status_change"
    only_if_missing_stage: bool = False
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CommitStageCommand:
    """Atomic unit of work: optional job write + stage event + snapshot projection."""

    event: StageEventInput
    job_id: UUID | None = None
    job_upsert: JobUpsert | None = None
    job_patch: JobPatch | None = None

    def __post_init__(self) -> None:
        if self.job_upsert is not None and self.job_patch is not None:
            raise ValueError("job_upsert and job_patch cannot both be provided")
        if self.job_upsert is None and self.job_id is None:
            raise ValueError("job_id is required unless job_upsert is provided")
        if not self.event.status.strip():
            raise ValueError("event.status must be non-empty")


@dataclass(frozen=True, slots=True)
class JobQuery:
    """Snapshot-based queue filter criteria."""

    ready_for_stage: Stage | None = None
    filter_status: str | None = None
    extract_status: str | None = None
    assess_status: str | None = None
    apply_status: str | None = None
    source: str | None = None
    limit: int = 100


@dataclass(frozen=True, slots=True)
class JobSnapshot:
    """Projected per-stage statuses from job_current_state."""

    job_id: UUID
    filter_status: str | None
    extract_status: str | None
    assess_status: str | None
    apply_status: str | None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class JobRecord:
    """Canonical job row joined with its current snapshot statuses."""

    id: UUID
    raw_url: str
    source: str
    source_id: str | None
    title: str | None
    company: str | None
    description: str | None
    raw_payload: dict[str, Any]
    created_at: datetime
    filter_status: str | None = None
    extract_status: str | None = None
    assess_status: str | None = None
    apply_status: str | None = None


@dataclass(frozen=True, slots=True)
class JobEventRecord:
    """Persisted append-only event row from job_events."""

    id: UUID
    job_id: UUID
    stage: Stage
    event_type: str
    status: str
    payload: dict[str, Any]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class CommitStageResult:
    """Outcome of committing one stage transition."""

    job_id: UUID
    event: JobEventRecord
    snapshot: JobSnapshot


@dataclass(frozen=True, slots=True)
class AssessmentProfileRecord:
    """Active versioned candidate assessment profile from assessment_profiles."""

    id: UUID
    name: str
    is_active: bool
    version: int
    profile: dict[str, Any]
    rules: dict[str, Any]
    thresholds: dict[str, Any]
    created_at: datetime
    updated_at: datetime
