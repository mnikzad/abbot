import asyncio
import logging
from contextlib import suppress

from fastapi import APIRouter, Request, Response

from tools.job_scraper.handler import scrape_job_post
from tools.job_scraper.schemas import ScrapeRequest, ScrapeResponse

logger = logging.getLogger(__name__)
router = APIRouter()

_DISCONNECT_POLL_SECONDS = 0.25


async def _wait_for_disconnect(request: Request) -> None:
    while True:
        if await request.is_disconnected():
            return
        await asyncio.sleep(_DISCONNECT_POLL_SECONDS)


@router.post("/scrape", response_model=ScrapeResponse)
async def scrape_endpoint(
    request: Request, payload: ScrapeRequest
) -> ScrapeResponse | Response:
    """Scrape a job posting URL using Tier 1 HTTP and Tier 2 browser fallback."""
    scrape_task = asyncio.create_task(scrape_job_post(payload))
    disconnect_task = asyncio.create_task(_wait_for_disconnect(request))
    try:
        done, _ = await asyncio.wait(
            {scrape_task, disconnect_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        if scrape_task in done:
            return await scrape_task
        logger.info(
            "Client disconnected; cancelling scrape job_id=%s url=%s",
            payload.job_id,
            payload.url,
        )
        scrape_task.cancel()
        with suppress(asyncio.CancelledError):
            await scrape_task
        return Response(status_code=499)
    finally:
        disconnect_task.cancel()
        with suppress(asyncio.CancelledError):
            await disconnect_task
