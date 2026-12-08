from fastapi import APIRouter

from tools.job_scraper.schemas import ScrapeRequest, ScrapeResponse
from tools.job_scraper.handler import scrape_job_post

router = APIRouter()


@router.post("/scrape", response_model=ScrapeResponse)
async def scrape_endpoint(payload: ScrapeRequest) -> ScrapeResponse:
    """Scrape a job posting URL using Tier 1 HTTP and Tier 2 browser fallback."""
    return await scrape_job_post(payload)
