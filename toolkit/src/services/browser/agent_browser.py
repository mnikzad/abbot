from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import socket
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.config import settings
from services.browser.base import OnReadyHook, get_profile_lock
from services.web.base import (
    EngineExecutionError,
    EngineUnavailableError,
    PageContent,
)
from services.web.html_parser import extract_text

logger = logging.getLogger("toolkit.services.agent_browser")

_SINGLETON_FILES = ("SingletonLock", "SingletonSocket", "SingletonCookie")


@dataclass(slots=True)
class CommandOutput:
    """Raw output from invoking the agent-browser CLI."""

    returncode: int
    stdout: str
    stderr: str


def resolve_agent_browser(binary: str | None = None) -> str | None:
    """Locate the agent-browser CLI binary on PATH (or via explicit path)."""
    target = binary or settings.agent_browser_bin
    if os.path.isabs(target) or os.sep in target:
        candidate = Path(target)
        return str(candidate) if candidate.is_file() and os.access(candidate, os.X_OK) else None
    return shutil.which(target)


def _clear_stale_profile_locks(profile_dir: Path) -> None:
    """Remove Chromium Singleton* locks left behind by a dead process or prior container."""
    lock_path = profile_dir / "SingletonLock"
    if lock_path.is_symlink():
        try:
            host, sep, pid_str = os.readlink(lock_path).rpartition("-")
        except OSError:
            host, sep, pid_str = "", "", ""
        if sep and host == socket.gethostname() and pid_str.isdigit():
            try:
                os.kill(int(pid_str), 0)
                return
            except ProcessLookupError:
                pass
            except PermissionError:
                return
    for name in _SINGLETON_FILES:
        path = profile_dir / name
        if path.exists() or path.is_symlink():
            path.unlink(missing_ok=True)


def parse_cli_json(raw: str) -> Any:
    """Parse agent-browser --json stdout, unwrapping standard envelopes."""
    text = raw.strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return text

    if isinstance(parsed, dict) and "success" in parsed:
        if parsed.get("success") is False:
            msg = parsed.get("error") or parsed.get("message") or "agent-browser error"
            raise EngineExecutionError(str(msg), tool="agent_browser")
        if "data" in parsed:
            return parsed["data"]
    return parsed


def find_matching_ref(snapshot_data: Any, pattern: re.Pattern[str]) -> str | None:
    """Find the first interactive button/link ref matching pattern in snapshot -i output."""
    if isinstance(snapshot_data, dict):
        refs = snapshot_data.get("refs")
        if isinstance(refs, dict):
            for ref_id, meta in refs.items():
                if not isinstance(meta, dict):
                    continue
                role = str(meta.get("role") or "").lower()
                name = str(meta.get("name") or meta.get("label") or "")
                if role in {"button", "link", ""} and pattern.search(name):
                    return ref_id if str(ref_id).startswith("@") else f"@{ref_id}"
        for key in ("nodes", "elements", "snapshot"):
            if snapshot_data.get(key) is not None:
                found = find_matching_ref(snapshot_data[key], pattern)
                if found:
                    return found
    elif isinstance(snapshot_data, list):
        for item in snapshot_data:
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "").lower()
            name = str(item.get("name") or item.get("text") or "")
            ref = item.get("ref") or item.get("id")
            if ref and role in {"button", "link", ""} and pattern.search(name):
                return str(ref) if str(ref).startswith("@") else f"@{ref}"
            if found := find_matching_ref(list(item.values()), pattern):
                return found
    elif isinstance(snapshot_data, str):
        for line in snapshot_data.splitlines():
            if pattern.search(line):
                if m := re.search(r"(?:\[ref=(@?e\d+)\]|(@e\d+))", line):
                    val = m.group(1) or m.group(2)
                    return val if val.startswith("@") else f"@{val}"
    return None


class AgentBrowserService:
    """Pure browser service backed by agent-browser (--profile or --cdp)."""

    name = "agent_browser"

    def __init__(
        self,
        *,
        binary: str | None = None,
        profile_dir: Path | None = None,
        cdp_url: str | None = None,
        timeout_seconds: int | None = None,
        settle_seconds: int | None = None,
        wait_ms: int | None = None,
        idle_timeout_ms: int | None = None,
    ) -> None:
        self.binary = binary or settings.agent_browser_bin
        self.profile_dir = (profile_dir or settings.profile_dir).expanduser()
        self.cdp_url = settings.cdp_url if cdp_url is None else (cdp_url or None)
        self.timeout_seconds = settings.render_timeout_seconds if timeout_seconds is None else timeout_seconds
        self.settle_seconds = settings.render_settle_seconds if settle_seconds is None else settle_seconds
        self.wait_ms = settings.render_wait_ms if wait_ms is None else wait_ms
        self.idle_timeout_ms = settings.browser_idle_timeout_ms if idle_timeout_ms is None else idle_timeout_ms

    @property
    def binary_path(self) -> str | None:
        return resolve_agent_browser(self.binary)

    def is_available(self) -> bool:
        return self.binary_path is not None

    def _build_base_flags(self) -> list[str]:
        """Return either --cdp <url> or --profile <dir>."""
        if self.cdp_url:
            return ["--cdp", self.cdp_url]
        flags = ["--profile", str(self.profile_dir)]
        if Path("/usr/bin/chromium").exists():
            flags.extend(["--executable-path", "/usr/bin/chromium"])
        return flags

    async def click_matching(self, pattern: re.Pattern[str]) -> bool:
        """InteractivePage implementation: snapshot -i and click first matching ref."""
        ref = find_matching_ref(await self._run_json("snapshot", "-i"), pattern)
        if not ref:
            return False
        await self._run_cli("click", ref)
        await asyncio.sleep(0.3)
        return True

    async def close(self) -> None:
        """Close the active agent-browser session."""
        with suppress(BaseException):
            await asyncio.shield(self._run_cli("close", timeout_seconds=5.0))

    async def _run_cli(
        self,
        *args: str,
        timeout_seconds: float | None = None,
    ) -> CommandOutput:
        exe = resolve_agent_browser(self.binary)
        if not exe:
            raise EngineUnavailableError(f"'{self.binary}' CLI was not found on PATH", tool="agent_browser")

        cmd = [exe, *self._build_base_flags(), *args]
        effective_timeout = float(self.timeout_seconds if timeout_seconds is None else timeout_seconds)
        env = os.environ.copy()
        if not self.cdp_url and self.idle_timeout_ms is not None:
            env["AGENT_BROWSER_IDLE_TIMEOUT_MS"] = str(self.idle_timeout_ms)

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=effective_timeout)
        except asyncio.CancelledError:
            if proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
            raise
        except TimeoutError as exc:
            if proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
            raise EngineExecutionError(
                f"agent-browser command timed out after {effective_timeout}s: {' '.join(args)}",
                tool="agent_browser",
            ) from exc

        stdout = stdout_b.decode("utf-8", errors="replace")
        stderr = stderr_b.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            detail = stderr.strip() or stdout.strip() or f"exit code {proc.returncode}"
            raise EngineExecutionError(f"agent-browser {' '.join(args[:2])} failed: {detail}", tool="agent_browser")
        return CommandOutput(returncode=proc.returncode, stdout=stdout, stderr=stderr)

    async def _run_json(self, *args: str, timeout_seconds: float | None = None) -> Any:
        return parse_cli_json((await self._run_cli(*args, "--json", timeout_seconds=timeout_seconds)).stdout)

    async def fetch(self, url: str) -> PageContent:
        return await self.fetch_page(url)

    async def fetch_page(
        self,
        url: str,
        *,
        wait_for_selector: str | None = None,
        min_chars: int = 250,
        on_ready: OnReadyHook | None = None,
    ) -> PageContent:
        if not self.is_available():
            raise EngineUnavailableError(f"'{self.binary}' CLI was not found on PATH", tool="agent_browser")

        if self.cdp_url:
            return await self._fetch_page_unlocked(
                url, wait_for_selector=wait_for_selector, min_chars=min_chars, on_ready=on_ready
            )

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        async with get_profile_lock(self.profile_dir):
            _clear_stale_profile_locks(self.profile_dir)
            return await self._fetch_page_unlocked(
                url, wait_for_selector=wait_for_selector, min_chars=min_chars, on_ready=on_ready
            )

    async def _fetch_page_unlocked(
        self,
        url: str,
        *,
        wait_for_selector: str | None,
        min_chars: int,
        on_ready: OnReadyHook | None,
    ) -> PageContent:
        warnings: list[str] = []
        try:
            await self._run_cli("open", url)
            await self._run_cli("wait", "--load", "domcontentloaded")
            with suppress(EngineExecutionError):
                await self._run_cli(
                    "wait",
                    "--fn",
                    f"document.body && document.body.innerText.trim().length >= {int(min_chars)}",
                    timeout_seconds=float(self.settle_seconds),
                )
            if wait_for_selector:
                await self._run_cli("wait", wait_for_selector)
            if self.wait_ms > 0:
                await asyncio.sleep(self.wait_ms / 1000.0)

            if on_ready is not None:
                try:
                    await on_ready(self)
                except EngineExecutionError as exc:
                    warnings.append(f"on_ready hook skipped: {exc.message}")

            url_data = await self._run_json("get", "url")
            final_url = (url_data.get("url") if isinstance(url_data, dict) else str(url_data or url)) or url

            html: str | None = None
            try:
                html_data = await self._run_json("eval", "document.documentElement.outerHTML")
                html = (html_data.get("result") or html_data.get("value")) if isinstance(html_data, dict) else (
                    html_data if isinstance(html_data, str) else None
                )
            except EngineExecutionError as exc:
                warnings.append(f"DOM HTML eval failed, falling back to get text: {exc.message}")

            text = extract_text(html) if html else ""
            if not text.strip():
                with suppress(EngineExecutionError):
                    text_data = await self._run_json("get", "text", "body")
                    body_text = text_data.get("text") if isinstance(text_data, dict) else str(text_data or "")
                    text = body_text.strip()

            return PageContent(url=url, final_url=final_url, status_code=200, html=html, text=text, warnings=warnings)
        except BaseException:
            await self.close()
            raise
