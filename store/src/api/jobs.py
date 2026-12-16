from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from api.deps import get_jobs_repo
from api.schemas import (
    BatchCommitStageRequest,
    BatchCommitStageResponse,
    CommitStageRequest,
    CommitStageResponse,
    JobListResponse,
    JobResponse,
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


@router.post("/commit-stage")
async def commit_stage(
    payload: CommitStageRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> CommitStageResponse:
    """Atomically commit a single job write, stage event, and snapshot update."""
    result = await repo.commit_stage(payload.to_domain())
    return CommitStageResponse.from_domain(result)


@router.post("/commit-stage/batch")
async def commit_stage_batch(
    payload: BatchCommitStageRequest,
    repo: Annotated[JobsRepository, Depends(get_jobs_repo)],
) -> BatchCommitStageResponse:
    """Atomically commit a batch of stage transitions in one database transaction."""
    commands = [item.to_domain() for item in payload.items]
    results = await repo.commit_stage_batch(commands)
    return BatchCommitStageResponse(
        results=[CommitStageResponse.from_domain(r) for r in results]
    )
