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


class FilterStatus(StrEnum):
    """Canonical filter stage statuses."""

    PENDING = "pending"
    PASSED = "passed"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"


class ExtractOutcome(StrEnum):
    """Canonical extraction stage outcomes."""

    EXTRACTED = "extracted"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"
    NEEDS_HUMAN = "needs_human"


class AssessStatus(StrEnum):
    """Canonical assessment triage outcomes matching GLOSSARY.md."""

    SHORTLISTED = "shortlisted"
    MAYBE = "maybe"
    SKIPPED = "skipped"
    INCOMPLETE = "incomplete"


class ConfidenceLevel(StrEnum):
    """Confidence tier for an assessment score."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class AssessmentMethod(StrEnum):
    """Evaluation path used to produce an assessment."""

    LLM_RUBRIC = "llm_rubric"
    DETERMINISTIC_GATE = "deterministic_gate"


class KnockoutVerdict(StrEnum):
    """Verdict for a knockout eligibility constraint."""

    MET = "met"
    UNMET = "unmet"
    UNKNOWN = "unknown"


class CriterionVerdict(StrEnum):
    """Verdict for a weighted assessment criterion."""

    MET = "met"
    PARTIAL = "partial"
    UNMET = "unmet"
    UNKNOWN = "unknown"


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
class JobWrite:
    """Internal atomic unit of work: optional job write + stage event + snapshot projection."""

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
class StageCommandResult:
    """Outcome of executing one domain stage command."""

    job_id: UUID
    event: JobEventRecord
    snapshot: JobSnapshot


@dataclass(frozen=True, slots=True)
class IntakeCommand:
    """Discovered job link submitted by an intake workflow."""

    source: str
    raw_url: str
    source_id: str | None = None
    title: str | None = None
    company: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError("source must be non-empty")
        if not self.raw_url.strip():
            raise ValueError("raw_url must be non-empty")


@dataclass(frozen=True, slots=True)
class FilterDecisionCommand:
    """Pre-extraction filter and deduplication decision for a job."""

    job_id: UUID
    passed: bool
    reason: str
    duplicate: bool = False
    canonical_url: str | None = None
    dedupe_reason: str | None = None
    needs_page: bool = False
    rule_label: str | None = None
    evidence: str | None = None
    profile_version: int | None = None

    def __post_init__(self) -> None:
        if not self.reason.strip():
            raise ValueError("reason must be non-empty")

    @property
    def derived_status(self) -> FilterStatus:
        """Derive canonical filter_status without allowing contradictory combinations."""
        if not self.passed:
            return FilterStatus.REJECTED
        if self.duplicate:
            return FilterStatus.DUPLICATE
        return FilterStatus.PASSED

    def to_event_payload(self) -> dict[str, Any]:
        """Serialize structured filter and deduplication facts for job_events.payload."""
        filter_payload: dict[str, Any] = {
            "pass": self.passed,
            "reason": self.reason,
            "needs_page": self.needs_page,
        }
        if self.rule_label is not None:
            filter_payload["rule_label"] = self.rule_label
        if self.evidence is not None:
            filter_payload["evidence"] = self.evidence
        if self.profile_version is not None:
            filter_payload["profile_version"] = self.profile_version

        dedupe_payload: dict[str, Any] = {
            "canonical_url": self.canonical_url,
            "duplicate": self.duplicate,
            "reason": self.dedupe_reason,
        }
        return {"filter": filter_payload, "dedupe": dedupe_payload}


@dataclass(frozen=True, slots=True)
class ExtractionCommand:
    """Outcome of scraping/extracting a job posting page."""

    job_id: UUID
    outcome: ExtractOutcome
    title: str | None = None
    company: str | None = None
    description: str | None = None
    raw_payload_patch: dict[str, Any] = field(default_factory=dict)
    reason: str | None = None
    error: str | None = None
    request_id: str | None = None

    def __post_init__(self) -> None:
        if self.outcome == ExtractOutcome.EXTRACTED:
            if not self.description or not self.description.strip():
                raise ValueError("description must be non-empty when outcome is 'extracted'")


@dataclass(frozen=True, slots=True)
class CriterionResult:
    """Evaluation output for a single weighted rubric criterion."""

    id: str
    label: str
    weight: float
    verdict: CriterionVerdict
    score: float | None
    evidence: str

    def __post_init__(self) -> None:
        if self.score is not None and not (0.0 <= self.score <= 100.0):
            raise ValueError(f"criterion score must be between 0 and 100, got {self.score}")


@dataclass(frozen=True, slots=True)
class KnockoutResult:
    """Evaluation output for a single knockout rule."""

    id: str
    label: str
    verdict: KnockoutVerdict
    passed: bool | None
    evidence: str
    matched_deterministically: bool = False


@dataclass(frozen=True, slots=True)
class AssessmentProvenance:
    """Metadata describing how and when an assessment was produced."""

    profile_version: int | None = None
    rules_version: int | None = None
    model: str | None = None
    prompt_version: str | None = None
    fact_source: str | None = None
    assessed_at: str | None = None


@dataclass(frozen=True, slots=True)
class AssessmentCommand:
    """Completed assessment or incomplete marker for a job posting."""

    job_id: UUID
    recommended_status: AssessStatus
    score: float | None = None
    confidence: ConfidenceLevel | None = None
    method: AssessmentMethod | None = None
    criteria_results: tuple[CriterionResult, ...] = ()
    knockout_results: tuple[KnockoutResult, ...] = ()
    highlights: tuple[str, ...] = ()
    red_flags: tuple[str, ...] = ()
    open_questions: tuple[str, ...] = ()
    provenance: AssessmentProvenance | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if self.recommended_status == AssessStatus.INCOMPLETE:
            if self.score is not None:
                raise ValueError("score must be None when recommended_status is 'incomplete'")
            if not self.reason or not self.reason.strip():
                raise ValueError("reason must be non-empty when recommended_status is 'incomplete'")
        else:
            if self.confidence is None:
                raise ValueError("confidence is required for scored/deterministic assessments")
            if self.method is None:
                raise ValueError("method is required for scored/deterministic assessments")
            if self.score is not None and not (0.0 <= self.score <= 100.0):
                raise ValueError(f"assessment score must be between 0 and 100, got {self.score}")

    def to_event_payload(self) -> dict[str, Any]:
        """Serialize assessment judgment facts for job_events.payload."""
        if self.recommended_status == AssessStatus.INCOMPLETE:
            return {
                "recommended_status": self.recommended_status.value,
                "score": None,
                "reason": self.reason,
                "open_questions": list(self.open_questions),
            }
        assert self.confidence is not None
        assert self.method is not None
        prov = self.provenance or AssessmentProvenance()
        return {
            "recommended_status": self.recommended_status.value,
            "score": self.score,
            "confidence": self.confidence.value,
            "method": self.method.value,
            "criteria_results": [
                {
                    "id": c.id,
                    "label": c.label,
                    "weight": c.weight,
                    "verdict": c.verdict.value,
                    "score": c.score,
                    "evidence": c.evidence,
                }
                for c in self.criteria_results
            ],
            "knockout_results": [
                {
                    "id": k.id,
                    "label": k.label,
                    "verdict": k.verdict.value,
                    "passed": k.passed,
                    "evidence": k.evidence,
                    "matched_deterministically": k.matched_deterministically,
                }
                for k in self.knockout_results
            ],
            "highlights": list(self.highlights),
            "red_flags": list(self.red_flags),
            "open_questions": list(self.open_questions),
            "provenance": {
                "profile_version": prov.profile_version,
                "rules_version": prov.rules_version,
                "model": prov.model,
                "prompt_version": prov.prompt_version,
                "fact_source": prov.fact_source,
                "assessed_at": prov.assessed_at,
            },
        }


@dataclass(frozen=True, slots=True)
class ApplicationDraftCommand:
    """Draft application form prefill produced by extract.form."""

    job_id: UUID
    form_prefill: dict[str, Any] = field(default_factory=dict)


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


@dataclass(frozen=True, slots=True)
class UpdateAssessmentProfileCommand:
    """Command to update the active candidate assessment profile."""

    profile: dict[str, Any]
    rules: dict[str, Any] | None = None
    thresholds: dict[str, Any] | None = None
    expected_version: int | None = None

    def __post_init__(self) -> None:
        summary = self.profile.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError("profile.summary must be a non-empty string")
        if self.expected_version is not None and self.expected_version < 1:
            raise ValueError("expected_version must be >= 1")
