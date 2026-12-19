from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from api.deps import get_jobs_repo
from api.schemas import (
    ApplicationDraftRequest,
    AssessmentRequest,
    BatchApplicationDraftRequest,
    BatchAssessmentRequest,
    BatchExtractionRequest,
    BatchFilterDecisionRequest,
    BatchIntakeRequest,
    BatchStageCommandResponse,
    ExtractionRequest,
    FilterDecisionRequest,
    IntakeRequest,
    JobEventResponse,
    JobListResponse,
    JobResponse,
    StageCommandResponse,
)
from domain.models import JobQuery, Stage
from repositories.jobs_repo import JobsRepository

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("")
async def list_jobs(
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
    ready_for_stage: Annotated[Stage | None, Query()] = None,
    filter_status: Annotated[str | None, Query()] = None,
    extract_status: Annotated[str | None, Query()] = None,
    assess_status: Annotated[str | None, Query()] = None,
    apply_status: Annotated[str | None, Query()] = None,
    source: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> JobListResponse:
    """List jobs filtered by stage readiness or explicit snapshot statuses."""
    query = JobQuery(
        ready_for_stage=ready_for_stage,
        filter_status=filter_status,
        extract_status=extract_status,
        assess_status=assess_status,
        apply_status=apply_status,
        source=source,
        limit=limit,
    )
    records = await repo.list_jobs(query)
    items = [JobResponse.from_domain(r) for r in records]
    return JobListResponse(items=items, count=len(items))


@router.get("/{job_id}")
async def get_job(
    job_id: UUID,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> JobResponse:
    """Fetch a single job joined with its snapshot statuses."""
    record = await repo.get_job(job_id)
    return JobResponse.from_domain(record)


@router.get("/{job_id}/events")
async def list_job_events(
    job_id: UUID,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
    stage: Annotated[Stage | None, Query()] = None,
) -> list[JobEventResponse]:
    """List append-only events for a job newest-first, optionally filtered by stage."""
    events = await repo.list_events(job_id, stage=stage)
    return [JobEventResponse.from_domain(event) for event in events]


@router.post("/intake")
async def record_intake(
    payload: IntakeRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> StageCommandResponse:
    """Upsert a discovered job link and emit an idempotent pending filter event."""
    result = await repo.record_intake(payload.to_domain())
    return StageCommandResponse.from_domain(result)


@router.post("/intake/batch")
async def record_intake_batch(
    payload: BatchIntakeRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> BatchStageCommandResponse:
    """Atomically record a batch of discovered job links."""
    commands = [item.to_domain() for item in payload.items]
    results = await repo.record_intake_batch(commands)
    return BatchStageCommandResponse(
        results=[StageCommandResponse.from_domain(r) for r in results]
    )


@router.post("/filter/batch")
async def record_filter_batch(
    payload: BatchFilterDecisionRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> BatchStageCommandResponse:
    """Atomically record a batch of filter and deduplication decisions."""
    commands = [item.to_domain(item.job_id) for item in payload.items]
    results = await repo.record_filter_batch(commands)
    return BatchStageCommandResponse(
        results=[StageCommandResponse.from_domain(r) for r in results]
    )


@router.post("/{job_id}/filter")
async def record_filter(
    job_id: UUID,
    payload: FilterDecisionRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> StageCommandResponse:
    """Record a filter and deduplication decision for one job."""
    result = await repo.record_filter(payload.to_domain(job_id))
    return StageCommandResponse.from_domain(result)


@router.post("/extraction/batch")
async def record_extraction_batch(
    payload: BatchExtractionRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> BatchStageCommandResponse:
    """Atomically record a batch of extraction outcomes."""
    commands = [item.to_domain(item.job_id) for item in payload.items]
    results = await repo.record_extraction_batch(commands)
    return BatchStageCommandResponse(
        results=[StageCommandResponse.from_domain(r) for r in results]
    )


@router.post("/{job_id}/extraction")
async def record_extraction(
    job_id: UUID,
    payload: ExtractionRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> StageCommandResponse:
    """Record an extraction outcome for one job."""
    result = await repo.record_extraction(payload.to_domain(job_id))
    return StageCommandResponse.from_domain(result)


@router.post("/assessment/batch")
async def record_assessment_batch(
    payload: BatchAssessmentRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> BatchStageCommandResponse:
    """Atomically record a batch of assessment results."""
    commands = [item.to_domain(item.job_id) for item in payload.items]
    results = await repo.record_assessment_batch(commands)
    return BatchStageCommandResponse(
        results=[StageCommandResponse.from_domain(r) for r in results]
    )


@router.post("/{job_id}/assessment")
async def record_assessment(
    job_id: UUID,
    payload: AssessmentRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> StageCommandResponse:
    """Record an assessment result for one job."""
    result = await repo.record_assessment(payload.to_domain(job_id))
    return StageCommandResponse.from_domain(result)


@router.post("/application-draft/batch")
async def record_application_draft_batch(
    payload: BatchApplicationDraftRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> BatchStageCommandResponse:
    """Atomically record a batch of draft application form prefills."""
    commands = [item.to_domain(item.job_id) for item in payload.items]
    results = await repo.record_application_draft_batch(commands)
    return BatchStageCommandResponse(
        results=[StageCommandResponse.from_domain(r) for r in results]
    )


@router.post("/{job_id}/application-draft")
async def record_application_draft(
    job_id: UUID,
    payload: ApplicationDraftRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> StageCommandResponse:
    """Record a draft application form prefill for one job."""
    result = await repo.record_application_draft(payload.to_domain(job_id))
    return StageCommandResponse.from_domain(result)
