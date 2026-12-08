from typing import Any

from services.browser.agent_browser import AgentBrowserService
from services.browser.registry import browser_registry
from tools.base import ToolBase, ToolMetadata
from tools.job_scraper.router import router
from tools.job_scraper.schemas import ScrapeRequest, ScrapeResponse


class ScraperTool(ToolBase):
    """MCP-like tool for tiered job-post scraping."""

    metadata = ToolMetadata(
        name="Web Scraper",
        slug="scraper",
        version="0.1.0",
        description=(
            "Extract job-post title, company, description, and provenance metadata "
            "using Tier 1 HTTP fetch with automatic Tier 2 headless browser fallback."
        ),
        input_schema=ScrapeRequest.model_json_schema(),
        output_schema=ScrapeResponse.model_json_schema(),
    )
    router = router

    async def start(self) -> None:
        browser_registry.register_if_absent("agent_browser", AgentBrowserService)

    async def health(self) -> dict[str, Any]:
        ab = browser_registry.get("agent_browser") or AgentBrowserService()
        return {
            "status": "ok",
            "engines": ["http", *(browser_registry.names() or ["agent_browser"])],
            "browser_available": ab.is_available(),
        }


scraper_tool = ScraperTool()
