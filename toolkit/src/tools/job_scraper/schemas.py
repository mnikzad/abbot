from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class ScrapeStatus(StrEnum):
    """Explicit domain outcome taxonomy for job-post scraping."""

    EXTRACTED = "extracted"
    NEEDS_HUMAN = "needs_human"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


class ScrapeRequest(BaseModel):
    """Request payload for POST /tools/scraper/scrape."""

    job_id: str = Field(..., min_length=1)
    url: str = Field(..., min_length=1)
    backend: str = "auto"
    wait_for_selector: str | None = None


class RetrievalMetadata(BaseModel):
    """Provenance metadata for how the job page was retrieved."""

    tier: Literal["http", "agent_browser", "playwright"]
    backend: str
    retrieved_at: datetime
    warnings: list[str] = Field(default_factory=list)


class RawPayloadPatch(BaseModel):
    """Structured metadata patch merged into jobs.raw_payload."""

    canonical_url: str
    apply_url: str | None = None
    retrieval: RetrievalMetadata


class ScrapedJob(BaseModel):
    """Normalized job-post fields returned when status == 'extracted'."""

    title: str | None = None
    company: str | None = None
    description: str = Field(..., min_length=1)
    raw_payload_patch: RawPayloadPatch


class ScrapeResponse(BaseModel):
    """Response payload for POST /tools/scraper/scrape."""

    status: ScrapeStatus
    reason: str | None = None
    job: ScrapedJob | None = None
    error: str | None = None
