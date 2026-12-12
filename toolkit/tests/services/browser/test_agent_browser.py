import asyncio
import json
import re
from pathlib import Path

import pytest

from services.browser.agent_browser import (
    AgentBrowserService,
    find_matching_ref,
    parse_cli_json,
)
from services.web.base import EngineExecutionError


def test_parse_cli_json_unwraps_and_raises():
    assert parse_cli_json('{"success": true, "data": {"url": "https://x.test"}}') == {
        "url": "https://x.test"
    }
    with pytest.raises(EngineExecutionError):
        parse_cli_json('{"success": false, "error": "navigation failed"}')


def test_find_matching_ref_supports_dict_and_text_snapshots():
    pattern = re.compile(r"\b(?:see\s+more|show\s+more)\b", re.IGNORECASE)
    assert (
        find_matching_ref(
            {"refs": {"e14": {"role": "button", "name": "See more"}}},
            pattern,
        )
        == "@e14"
    )
    assert find_matching_ref('- button "Show more" [ref=e22]', pattern) == "@e22"
    assert (
        find_matching_ref(
            {"refs": {"e1": {"role": "button", "name": "Apply"}}},
            pattern,
        )
        is None
    )


def test_build_base_flags_profile_vs_cdp(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "exists", lambda self: False)
    profile_svc = AgentBrowserService(profile_dir=tmp_path / "prof", cdp_url="")
    assert profile_svc._build_base_flags() == ["--profile", str(tmp_path / "prof")]

    monkeypatch.setattr(Path, "exists", lambda self: str(self) == "/usr/bin/chromium")
    assert profile_svc._build_base_flags() == [
        "--profile",
        str(tmp_path / "prof"),
        "--executable-path",
        "/usr/bin/chromium",
    ]

    cdp_svc = AgentBrowserService(
        profile_dir=tmp_path / "prof", cdp_url="http://host.docker.internal:9222"
    )
    assert cdp_svc._build_base_flags() == ["--cdp", "http://host.docker.internal:9222"]


@pytest.mark.asyncio
async def test_agent_browser_fetch_page_keeps_browser_warm_on_success(monkeypatch, tmp_path):
    calls: list[list[str]] = []
    envs: list[dict[str, str]] = []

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
        if "env" in kwargs and kwargs["env"] is not None:
            envs.append(kwargs["env"])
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
        idle_timeout_ms=45_000,
    )

    async def expand_hook(page):
        await page.click_matching(re.compile(r"see more", re.IGNORECASE))

    res = await svc.fetch_page("https://jobs.example.com/1", on_ready=expand_hook)
    assert res.final_url == "https://jobs.example.com/1"
    assert "ML Engineer" in res.text

    flat_cmds = [" ".join(c) for c in calls]
    assert any("--profile" in c and "open https://jobs.example.com/1" in c for c in flat_cmds)
    assert any("click @e5" in c for c in flat_cmds)
    assert not any(c.endswith("close") for c in flat_cmds)
    assert envs and envs[0]["AGENT_BROWSER_IDLE_TIMEOUT_MS"] == "45000"

    calls.clear()
    await svc.fetch_page("https://jobs.example.com/2")
    assert not any("snapshot" in c for c in calls)


@pytest.mark.asyncio
async def test_agent_browser_fetch_page_closes_on_error(monkeypatch, tmp_path):
    calls: list[list[str]] = []

    class _FakeProc:
        def __init__(self, returncode: int = 0):
            self.returncode = returncode

        async def communicate(self):
            return b"", b"boom"

        def kill(self):
            pass

        async def wait(self):
            return self.returncode

    async def fake_exec(*cmd, **kwargs):
        calls.append(list(cmd))
        if "open" in cmd:
            return _FakeProc(returncode=1)
        return _FakeProc(returncode=0)

    monkeypatch.setattr("services.browser.agent_browser.resolve_agent_browser", lambda _bin=None: "/usr/bin/agent-browser")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    svc = AgentBrowserService(profile_dir=tmp_path / "prof", cdp_url="", wait_ms=0)
    with pytest.raises(EngineExecutionError):
        await svc.fetch_page("https://jobs.example.com/1")

    flat_cmds = [" ".join(c) for c in calls]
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


@pytest.mark.asyncio
async def test_agent_browser_cancel_kills_subprocess(monkeypatch, tmp_path):
    killed = False
    started = asyncio.Event()

    class _HangingProc:
        returncode = None

        async def communicate(self):
            started.set()
            await asyncio.sleep(5)
            return b"", b""

        def kill(self):
            nonlocal killed
            killed = True
            self.returncode = -9

        async def wait(self):
            return -9

    async def fake_exec(*cmd, **kwargs):
        return _HangingProc()

    monkeypatch.setattr("services.browser.agent_browser.resolve_agent_browser", lambda _bin=None: "/usr/bin/agent-browser")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    svc = AgentBrowserService(profile_dir=tmp_path / "prof", cdp_url="", timeout_seconds=10.0)
    task = asyncio.create_task(svc._run_cli("open", "https://example.com"))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert killed is True


def test_clear_stale_profile_locks_removes_foreign_container_locks(tmp_path):
    from services.browser.agent_browser import _clear_stale_profile_locks

    prof = tmp_path / "prof"
    prof.mkdir()
    (prof / "SingletonLock").symlink_to("950edaf2a663-43723")
    (prof / "SingletonSocket").symlink_to("/tmp/.org.chromium.Chromium.abc/SingletonSocket")
    (prof / "SingletonCookie").symlink_to("12345")

    _clear_stale_profile_locks(prof)

    assert not (prof / "SingletonLock").is_symlink()
    assert not (prof / "SingletonSocket").is_symlink()
    assert not (prof / "SingletonCookie").is_symlink()


def test_clear_stale_profile_locks_keeps_live_local_lock(tmp_path):
    import os
    import socket

    from services.browser.agent_browser import _clear_stale_profile_locks

    prof = tmp_path / "prof"
    prof.mkdir()
    lock = prof / "SingletonLock"
    lock.symlink_to(f"{socket.gethostname()}-{os.getpid()}")

    _clear_stale_profile_locks(prof)

    assert lock.is_symlink()
