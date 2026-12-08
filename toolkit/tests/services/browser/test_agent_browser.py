import asyncio
import json

import pytest

from services.browser.agent_browser import (
    AgentBrowserService,
    find_expand_ref,
    parse_cli_json,
)
from services.web.base import EngineExecutionError


def test_parse_cli_json_unwraps_and_raises():
    assert parse_cli_json('{"success": true, "data": {"url": "https://x.test"}}') == {
        "url": "https://x.test"
    }
    with pytest.raises(EngineExecutionError):
        parse_cli_json('{"success": false, "error": "navigation failed"}')


def test_find_expand_ref_supports_dict_and_text_snapshots():
    assert (
        find_expand_ref({"refs": {"e14": {"role": "button", "name": "See more"}}})
        == "@e14"
    )
    assert find_expand_ref('- button "Show more" [ref=e22]') == "@e22"
    assert find_expand_ref({"refs": {"e1": {"role": "button", "name": "Apply"}}}) is None


def test_build_base_flags_profile_vs_cdp(tmp_path):
    profile_svc = AgentBrowserService(profile_dir=tmp_path / "prof", cdp_url="")
    assert profile_svc._build_base_flags() == ["--profile", str(tmp_path / "prof")]

    cdp_svc = AgentBrowserService(
        profile_dir=tmp_path / "prof", cdp_url="http://host.docker.internal:9222"
    )
    assert cdp_svc._build_base_flags() == ["--cdp", "http://host.docker.internal:9222"]


@pytest.mark.asyncio
async def test_agent_browser_fetch_page_runs_sequence_and_closes(monkeypatch, tmp_path):
    calls: list[list[str]] = []

    class _FakeProc:
        def __init__(self, stdout: bytes, returncode: int = 0):
            self._stdout = stdout
            self.returncode = returncode

        async def communicate(self):
            return self._stdout, b""

        def kill(self):
            pass

        async def wait(self):
            return 0

    async def fake_exec(*cmd, **kwargs):
        calls.append(list(cmd))
        if "snapshot" in cmd:
            payload = {"success": True, "data": {"refs": {"e5": {"role": "button", "name": "See more"}}}}
            return _FakeProc(json.dumps(payload).encode())
        if "get" in cmd and "url" in cmd:
            return _FakeProc(json.dumps({"success": True, "data": {"url": "https://jobs.example.com/1"}}).encode())
        if "eval" in cmd:
            html = "<html><body><main><h1>ML Engineer</h1><p>" + ("Full job description. " * 20) + "</p></main></body></html>"
            return _FakeProc(json.dumps({"success": True, "data": {"result": html}}).encode())
        if "get" in cmd and "text" in cmd:
            return _FakeProc(json.dumps({"success": True, "data": {"text": ""}}).encode())
        return _FakeProc(b"{}")

    monkeypatch.setattr("services.browser.agent_browser.resolve_agent_browser", lambda _bin=None: "/usr/bin/agent-browser")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    svc = AgentBrowserService(
        profile_dir=tmp_path / "prof",
        cdp_url="",
        wait_ms=0,
    )
    res = await svc.fetch_page("https://jobs.example.com/1")
    assert res.final_url == "https://jobs.example.com/1"
    assert "ML Engineer" in res.text

    flat_cmds = [" ".join(c) for c in calls]
    assert any("--profile" in c and "open https://jobs.example.com/1" in c for c in flat_cmds)
    assert any("click @e5" in c for c in flat_cmds)
    assert flat_cmds[-1].endswith("close")


@pytest.mark.asyncio
async def test_agent_browser_timeout_kills_process(monkeypatch, tmp_path):
    killed = False

    class _HangingProc:
        returncode = None

        async def communicate(self):
            await asyncio.sleep(5)
            return b"", b""

        def kill(self):
            nonlocal killed
            killed = True

        async def wait(self):
            return -9

    async def fake_exec(*cmd, **kwargs):
        return _HangingProc()

    monkeypatch.setattr("services.browser.agent_browser.resolve_agent_browser", lambda _bin=None: "/usr/bin/agent-browser")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    svc = AgentBrowserService(profile_dir=tmp_path / "prof", cdp_url="", timeout_seconds=0.05)
    with pytest.raises(EngineExecutionError, match="timed out"):
        await svc._run_cli("open", "https://example.com")
    assert killed is True


@pytest.mark.asyncio
async def test_agent_browser_timeout_ignores_process_lookup_error(monkeypatch, tmp_path):
    class _ExitedProc:
        returncode = None

        async def communicate(self):
            await asyncio.sleep(5)
            return b"", b""

        def kill(self):
            raise ProcessLookupError("already exited")

        async def wait(self):
            return 0

    async def fake_exec(*cmd, **kwargs):
        return _ExitedProc()

    monkeypatch.setattr("services.browser.agent_browser.resolve_agent_browser", lambda _bin=None: "/usr/bin/agent-browser")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    svc = AgentBrowserService(profile_dir=tmp_path / "prof", cdp_url="", timeout_seconds=0.05)
    with pytest.raises(EngineExecutionError, match="timed out"):
        await svc._run_cli("open", "https://example.com")
