from uuid import uuid4

import pytest

from domain.models import (
    ApplicationDraftCommand,
    AssessmentCommand,
    AssessmentMethod,
    AssessStatus,
    ConfidenceLevel,
    CriterionResult,
    CriterionVerdict,
    ExtractionCommand,
    ExtractOutcome,
    FilterDecisionCommand,
    FilterStatus,
    IntakeCommand,
    JobPatch,
    JobUpsert,
    JobWrite,
    Stage,
    StageEventInput,
    UpdateAssessmentProfileCommand,
)


def test_job_write_accepts_upsert_without_job_id():
    cmd = JobWrite(
        job_upsert=JobUpsert(source="gmail", raw_url="https://example.com/jobs/1"),
        event=StageEventInput(stage=Stage.FILTER, status="pending", only_if_missing_stage=True),
    )
    assert cmd.job_id is None
    assert cmd.job_upsert is not None


def test_job_write_rejects_upsert_and_patch_together():
    with pytest.raises(ValueError, match="cannot both be provided"):
        JobWrite(
            job_id=uuid4(),
            job_upsert=JobUpsert(source="gmail", raw_url="https://example.com/jobs/1"),
            job_patch=JobPatch(title="Engineer"),
            event=StageEventInput(stage=Stage.EXTRACT, status="extracted"),
        )


def test_job_write_requires_job_id_without_upsert():
    with pytest.raises(ValueError, match="job_id is required"):
        JobWrite(
            job_patch=JobPatch(title="Engineer"),
            event=StageEventInput(stage=Stage.EXTRACT, status="extracted"),
        )


def test_job_write_rejects_blank_status():
    with pytest.raises(ValueError, match="non-empty"):
        JobWrite(
            job_id=uuid4(),
            event=StageEventInput(stage=Stage.FILTER, status="   "),
        )


def test_intake_command_rejects_blank_fields():
    with pytest.raises(ValueError, match="source"):
        IntakeCommand(source="  ", raw_url="https://example.com/1")
    with pytest.raises(ValueError, match="raw_url"):
        IntakeCommand(source="gmail", raw_url="  ")


def test_filter_decision_derives_status_without_contradictions():
    jid = uuid4()
    assert FilterDecisionCommand(job_id=jid, passed=False, duplicate=True, reason="blocked").derived_status == FilterStatus.REJECTED
    assert FilterDecisionCommand(job_id=jid, passed=True, duplicate=True, reason="email_snippet_ok").derived_status == FilterStatus.DUPLICATE
    assert FilterDecisionCommand(job_id=jid, passed=True, duplicate=False, reason="email_snippet_ok").derived_status == FilterStatus.PASSED


def test_extraction_command_requires_description_when_extracted():
    jid = uuid4()
    with pytest.raises(ValueError, match="description"):
        ExtractionCommand(job_id=jid, outcome=ExtractOutcome.EXTRACTED, description="   ")
    ok = ExtractionCommand(job_id=jid, outcome=ExtractOutcome.FAILED, reason="timeout")
    assert ok.description is None


def test_assessment_command_invariants():
    jid = uuid4()
    with pytest.raises(ValueError, match="between 0 and 100"):
        CriterionResult(
            id="tech",
            label="Tech",
            weight=50,
            verdict=CriterionVerdict.MET,
            score=105,
            evidence="Too high",
        )
    with pytest.raises(ValueError, match="score must be None"):
        AssessmentCommand(
            job_id=jid,
            recommended_status=AssessStatus.INCOMPLETE,
            score=10,
            reason="no_usable_job_text",
        )
    with pytest.raises(ValueError, match="confidence"):
        AssessmentCommand(
            job_id=jid,
            recommended_status=AssessStatus.SHORTLISTED,
            score=80,
            method=AssessmentMethod.LLM_RUBRIC,
        )
    cmd = AssessmentCommand(
        job_id=jid,
        recommended_status=AssessStatus.MAYBE,
        score=68.5,
        confidence=ConfidenceLevel.MEDIUM,
        method=AssessmentMethod.LLM_RUBRIC,
    )
    assert cmd.to_event_payload()["recommended_status"] == "maybe"


def test_application_draft_command_holds_prefill():
    cmd = ApplicationDraftCommand(job_id=uuid4(), form_prefill={"version": "stub_v1"})
    assert cmd.form_prefill["version"] == "stub_v1"


def test_update_assessment_profile_command_invariants():
    with pytest.raises(ValueError, match="summary"):
        UpdateAssessmentProfileCommand(profile={"summary": "  "})
    with pytest.raises(ValueError, match="expected_version"):
        UpdateAssessmentProfileCommand(
            profile={"summary": "Backend engineer"},
            expected_version=0,
        )
    cmd = UpdateAssessmentProfileCommand(
        profile={"summary": "Backend engineer"},
        expected_version=2,
    )
    assert cmd.rules is None
    assert cmd.thresholds is None
    assert cmd.expected_version == 2
