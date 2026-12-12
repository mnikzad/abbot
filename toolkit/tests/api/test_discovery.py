import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from core.registry import ToolRegistry
from main import app
from tools.base import ToolBase, ToolMetadata


class _DummyTool(ToolBase):
    metadata = ToolMetadata(
        name="Dummy",
        slug="dummy",
        version="0.1.0",
        description="Dummy test tool",
        input_schema={"type": "object"},
        output_schema={"type": "object"},
    )
    router = APIRouter()

    async def health(self) -> dict:
        return {"status": "ok"}


def test_tool_registry():
    tr = ToolRegistry()
    tool = _DummyTool()
    tr.register(tool)
    assert tr.get("dummy") is tool
    assert len(tr.all()) == 1
    with pytest.raises(ValueError):
        tr.register(tool)


def test_health_and_tools_endpoints():
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    h_data = health.json()
    assert h_data["status"] == "ok"
    assert "agent_browser_available" in h_data
    assert "playwright_available" in h_data
    assert "profile_dir" in h_data
    assert "cdp_url" in h_data
    assert "scraper" in h_data["tools"]

    tools = client.get("/tools")
    assert tools.status_code == 200
    t_data = tools.json()
    assert any(t["slug"] == "scraper" for t in t_data)
    scraper_meta = next(t for t in t_data if t["slug"] == "scraper")
    assert "properties" in scraper_meta["input_schema"]
    assert "properties" in scraper_meta["output_schema"]
