from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from domain.models import (
    ApplicationDraftCommand,
    AssessmentCommand,
    AssessmentMethod,
    AssessmentProfileRecord,
    AssessmentProvenance,
    AssessStatus,
    ConfidenceLevel,
    CriterionResult,
    CriterionVerdict,
    ExtractionCommand,
    ExtractOutcome,
    FilterDecisionCommand,
    IntakeCommand,
    JobEventRecord,
    JobRecord,
    JobSnapshot,
    KnockoutResult,
    KnockoutVerdict,
    Stage,
    StageCommandResult,
    UpdateAssessmentProfileCommand,
)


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


class StageCommandResponse(BaseModel):
    """Outcome of a single domain stage command."""

    job_id: UUID
    event: JobEventResponse
    snapshot: JobSnapshotResponse

    @classmethod
    def from_domain(cls, result: StageCommandResult) -> StageCommandResponse:
        return cls(
            job_id=result.job_id,
            event=JobEventResponse.from_domain(result.event),
            snapshot=JobSnapshotResponse.from_domain(result.snapshot),
        )


class BatchStageCommandResponse(BaseModel):
    """Outcome of a batch domain stage command transaction."""

    results: list[StageCommandResponse]


class IntakeRequest(BaseModel):
    """Discovered job link submitted by an intake workflow."""

    source: str = Field(min_length=1)
    raw_url: str = Field(min_length=1)
    source_id: str | None = None
    title: str | None = None
    company: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("source", "raw_url")
    @classmethod
    def _strip_required(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("must not be blank")
        return stripped

    def to_domain(self) -> IntakeCommand:
        return IntakeCommand(
            source=self.source,
            raw_url=self.raw_url,
            source_id=self.source_id,
            title=self.title,
            company=self.company,
            metadata=self.metadata,
        )


class BatchIntakeRequest(BaseModel):
    """Batch of discovered job links."""

    items: list[IntakeRequest]


class FilterDecisionRequest(BaseModel):
    """Filter and deduplication facts for one job."""

    passed: bool
    reason: str = Field(min_length=1)
    duplicate: bool = False
    canonical_url: str | None = None
    dedupe_reason: str | None = None
    needs_page: bool = False
    rule_label: str | None = None
    evidence: str | None = None
    profile_version: int | None = None

    @field_validator("reason")
    @classmethod
    def _strip_reason(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("reason must not be blank")
        return stripped

    def to_domain(self, job_id: UUID) -> FilterDecisionCommand:
        return FilterDecisionCommand(
            job_id=job_id,
            passed=self.passed,
            reason=self.reason,
            duplicate=self.duplicate,
            canonical_url=self.canonical_url,
            dedupe_reason=self.dedupe_reason,
            needs_page=self.needs_page,
            rule_label=self.rule_label,
            evidence=self.evidence,
            profile_version=self.profile_version,
        )


class FilterDecisionBatchItem(FilterDecisionRequest):
    """Filter decision item carrying target job_id for batch endpoints."""

    job_id: UUID


class BatchFilterDecisionRequest(BaseModel):
    """Batch of filter/dedupe decisions."""

    items: list[FilterDecisionBatchItem]


class ExtractedOutcomeRequest(BaseModel):
    """Successful page extraction facts for one job."""

    outcome: Literal["extracted"]
    title: str | None = None
    company: str | None = None
    description: str = Field(min_length=1)
    raw_payload_patch: dict[str, Any] = Field(default_factory=dict)

    @field_validator("description")
    @classmethod
    def _non_blank_description(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("description must not be blank when outcome is 'extracted'")
        return v

    def to_domain(self, job_id: UUID) -> ExtractionCommand:
        return ExtractionCommand(
            job_id=job_id,
            outcome=ExtractOutcome.EXTRACTED,
            title=self.title,
            company=self.company,
            description=self.description,
            raw_payload_patch=self.raw_payload_patch,
        )


class NonExtractedOutcomeRequest(BaseModel):
    """Non-extracted outcome facts for one job (leaves canonical jobs row untouched)."""

    outcome: Literal["failed", "unavailable", "needs_human"]
    reason: str | None = None
    error: str | None = None
    request_id: str | None = None

    def to_domain(self, job_id: UUID) -> ExtractionCommand:
        return ExtractionCommand(
            job_id=job_id,
            outcome=ExtractOutcome(self.outcome),
            reason=self.reason,
            error=self.error,
            request_id=self.request_id,
        )


ExtractionRequest = Annotated[
    ExtractedOutcomeRequest | NonExtractedOutcomeRequest,
    Field(discriminator="outcome"),
]


class ExtractedOutcomeBatchItem(ExtractedOutcomeRequest):
    """Successful extraction item carrying target job_id."""

    job_id: UUID


class NonExtractedOutcomeBatchItem(NonExtractedOutcomeRequest):
    """Non-extracted item carrying target job_id."""

    job_id: UUID


ExtractionBatchItem = Annotated[
    ExtractedOutcomeBatchItem | NonExtractedOutcomeBatchItem,
    Field(discriminator="outcome"),
]


class BatchExtractionRequest(BaseModel):
    """Batch of extraction outcomes."""

    items: list[ExtractionBatchItem]


class CriterionResultSchema(BaseModel):
    """Single weighted criterion evaluation."""

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    weight: float
    verdict: CriterionVerdict
    score: float | None = Field(default=None, ge=0, le=100)
    evidence: str

    def to_domain(self) -> CriterionResult:
        return CriterionResult(
            id=self.id,
            label=self.label,
            weight=self.weight,
            verdict=self.verdict,
            score=self.score,
            evidence=self.evidence,
        )


class KnockoutResultSchema(BaseModel):
    """Single knockout rule evaluation."""

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    verdict: KnockoutVerdict
    passed: bool | None = None
    evidence: str
    matched_deterministically: bool = False

    def to_domain(self) -> KnockoutResult:
        return KnockoutResult(
            id=self.id,
            label=self.label,
            verdict=self.verdict,
            passed=self.passed,
            evidence=self.evidence,
            matched_deterministically=self.matched_deterministically,
        )


class AssessmentProvenanceSchema(BaseModel):
    """Provenance metadata for a completed assessment."""

    profile_version: int | None = None
    rules_version: int | None = None
    model: str | None = None
    prompt_version: str | None = None
    fact_source: str | None = None
    assessed_at: str | None = None

    def to_domain(self) -> AssessmentProvenance:
        return AssessmentProvenance(
            profile_version=self.profile_version,
            rules_version=self.rules_version,
            model=self.model,
            prompt_version=self.prompt_version,
            fact_source=self.fact_source,
            assessed_at=self.assessed_at,
        )


class ScoredAssessmentRequest(BaseModel):
    """Scored LLM or deterministic-gate assessment facts."""

    recommended_status: Literal["shortlisted", "maybe", "skipped"]
    score: float | None = Field(default=None, ge=0, le=100)
    confidence: ConfidenceLevel
    method: AssessmentMethod
    criteria_results: list[CriterionResultSchema] = Field(default_factory=list)
    knockout_results: list[KnockoutResultSchema] = Field(default_factory=list)
    highlights: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    provenance: AssessmentProvenanceSchema = Field(default_factory=AssessmentProvenanceSchema)

    def to_domain(self, job_id: UUID) -> AssessmentCommand:
        return AssessmentCommand(
            job_id=job_id,
            recommended_status=AssessStatus(self.recommended_status),
            score=self.score,
            confidence=self.confidence,
            method=self.method,
            criteria_results=tuple(c.to_domain() for c in self.criteria_results),
            knockout_results=tuple(k.to_domain() for k in self.knockout_results),
            highlights=tuple(self.highlights),
            red_flags=tuple(self.red_flags),
            open_questions=tuple(self.open_questions),
            provenance=self.provenance.to_domain(),
        )


class IncompleteAssessmentRequest(BaseModel):
    """Incomplete assessment marker when a job lacks usable text."""

    recommended_status: Literal["incomplete"]
    score: Literal[None] = None
    reason: str = Field(min_length=1)
    open_questions: list[str] = Field(default_factory=list)

    @field_validator("reason")
    @classmethod
    def _strip_reason(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("reason must not be blank")
        return stripped

    def to_domain(self, job_id: UUID) -> AssessmentCommand:
        return AssessmentCommand(
            job_id=job_id,
            recommended_status=AssessStatus.INCOMPLETE,
            score=None,
            reason=self.reason,
            open_questions=tuple(self.open_questions),
        )


AssessmentRequest = Annotated[
    ScoredAssessmentRequest | IncompleteAssessmentRequest,
    Field(discriminator="recommended_status"),
]


class ScoredAssessmentBatchItem(ScoredAssessmentRequest):
    """Scored/deterministic assessment item carrying target job_id."""

    job_id: UUID


class IncompleteAssessmentBatchItem(IncompleteAssessmentRequest):
    """Incomplete assessment item carrying target job_id."""

    job_id: UUID


AssessmentBatchItem = Annotated[
    ScoredAssessmentBatchItem | IncompleteAssessmentBatchItem,
    Field(discriminator="recommended_status"),
]


class BatchAssessmentRequest(BaseModel):
    """Batch of assessment results."""

    items: list[AssessmentBatchItem]


class ApplicationDraftRequest(BaseModel):
    """Draft application form prefill for one job."""

    form_prefill: dict[str, Any] = Field(default_factory=dict)

    def to_domain(self, job_id: UUID) -> ApplicationDraftCommand:
        return ApplicationDraftCommand(job_id=job_id, form_prefill=self.form_prefill)


class ApplicationDraftBatchItem(ApplicationDraftRequest):
    """Application draft item carrying target job_id."""

    job_id: UUID


class BatchApplicationDraftRequest(BaseModel):
    """Batch of application form drafts."""

    items: list[ApplicationDraftBatchItem]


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


class CandidateProfileSchema(BaseModel):
    """Typed candidate profile payload matching assessment_profiles.profile."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1)
    target_roles: list[str]
    core_stack: list[str]
    languages: list[str]
    location_preferences: list[str]
    work_authorization: str
    notes: str

    @field_validator("summary")
    @classmethod
    def _strip_summary(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("summary must not be blank")
        return stripped


class UpdateActiveAssessmentProfileRequest(BaseModel):
    """Update payload for the active assessment profile."""

    model_config = ConfigDict(extra="forbid")

    profile: CandidateProfileSchema
    rules: dict[str, Any] | None = None
    thresholds: dict[str, Any] | None = None
    expected_version: int | None = Field(default=None, ge=1)

    def to_domain(self) -> UpdateAssessmentProfileCommand:
        return UpdateAssessmentProfileCommand(
            profile=self.profile.model_dump(),
            rules=self.rules,
            thresholds=self.thresholds,
            expected_version=self.expected_version,
        )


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
