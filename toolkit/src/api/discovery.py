from fastapi import APIRouter

from core.config import get_settings
from core.registry import registry
from services.browser.agent_browser import resolve_agent_browser
from tools.base import ToolMetadata

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    """Return service readiness, browser engine availability, and tool health."""
    settings = get_settings()
    ab_path = resolve_agent_browser(settings.agent_browser_bin)

    tool_health: dict[str, dict] = {}
    for tool in registry.all():
        tool_health[tool.metadata.slug] = await tool.health()

    return {
        "status": "ok",
        "agent_browser_available": ab_path is not None,
        "agent_browser_path": ab_path,
        "cdp_url": settings.cdp_url,
        "profile_dir": str(settings.profile_dir),
        "tools": tool_health,
    }


@router.get("/tools", response_model=list[ToolMetadata])
async def list_tools() -> list[ToolMetadata]:
    """Return metadata and JSON schemas for all registered tools."""
    return [tool.metadata for tool in registry.all()]
