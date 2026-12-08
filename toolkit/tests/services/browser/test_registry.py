from services.browser.agent_browser import AgentBrowserService
from services.browser.registry import BrowserRegistry


def test_browser_registry_idempotent_registration():
    br = BrowserRegistry()
    first = br.register_if_absent("agent_browser", AgentBrowserService)
    second = br.register_if_absent("agent_browser", AgentBrowserService)
    assert first is second
    assert br.names() == ["agent_browser"]
    assert br.get("agent_browser") is first
