from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.config import settings
from services.browser.base import get_profile_lock
from services.web.base import (
    EngineExecutionError,
    EngineUnavailableError,
    PageContent,
)
from services.web.html_parser import extract_text

logger = logging.getLogger("toolkit.services.agent_browser")

_EXPAND_LABEL_RE = re.compile(
    r"\b(?:see\s+more|show\s+more|read\s+more|view\s+more)\b",
    re.IGNORECASE,
)


@dataclass(slots=True)
class CommandOutput:
    """Raw output from invoking the agent-browser CLI."""

    returncode: int
    stdout: str
    stderr: str


def resolve_agent_browser(binary: str | None = None) -> str | None:
    """Resolve the agent-browser executable path if installed."""
    target = binary or settings.agent_browser_bin
    return shutil.which(target)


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
            error_msg = (
                parsed.get("error") or parsed.get("message") or "agent-browser error"
            )
            raise EngineExecutionError(str(error_msg), tool="agent_browser")
        if "data" in parsed:
            return parsed["data"]
    return parsed


def find_expand_ref(snapshot_data: Any) -> str | None:
    """Find an interactive ref for a 'See more' / 'Show more' button in snapshot -i --json."""
    if isinstance(snapshot_data, dict):
        refs = snapshot_data.get("refs")
        if isinstance(refs, dict):
            for ref_id, meta in refs.items():
                if not isinstance(meta, dict):
                    continue
                role = str(meta.get("role") or "").lower()
                name = str(meta.get("name") or meta.get("label") or "")
                if role in {"button", "link", ""} and _EXPAND_LABEL_RE.search(name):
                    return ref_id if str(ref_id).startswith("@") else f"@{ref_id}"

        nodes = snapshot_data.get("nodes") or snapshot_data.get("elements")
        if isinstance(nodes, list):
            for node in nodes:
                found = find_expand_ref(node)
                if found:
                    return found

        snapshot_text = snapshot_data.get("snapshot")
        if isinstance(snapshot_text, str):
            return find_expand_ref(snapshot_text)

    if isinstance(snapshot_data, list):
        for item in snapshot_data:
            if isinstance(item, dict):
                role = str(item.get("role") or "").lower()
                name = str(item.get("name") or item.get("text") or "")
                ref = item.get("ref") or item.get("id")
                if (
                    ref
                    and role in {"button", "link", ""}
                    and _EXPAND_LABEL_RE.search(name)
                ):
                    ref_str = str(ref)
                    return ref_str if ref_str.startswith("@") else f"@{ref_str}"
                nested = find_expand_ref(item)
                if nested:
                    return nested

    if isinstance(snapshot_data, str):
        for line in snapshot_data.splitlines():
            if _EXPAND_LABEL_RE.search(line):
                ref_match = re.search(r"(?:\[ref=(@?e\d+)\]|(@e\d+))", line)
                if ref_match:
                    ref_val = ref_match.group(1) or ref_match.group(2)
                    return ref_val if ref_val.startswith("@") else f"@{ref_val}"

    return None


class AgentBrowserService:
    """Shared Tier 2 browser engine backed by agent-browser (--profile or --cdp)."""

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
    ) -> None:
        self.binary = binary or settings.agent_browser_bin
        self.profile_dir = (profile_dir or settings.profile_dir).expanduser()
        self.cdp_url = settings.cdp_url if cdp_url is None else (cdp_url or None)
        self.timeout_seconds = (
            settings.render_timeout_seconds
            if timeout_seconds is None
            else timeout_seconds
        )
        self.settle_seconds = (
            settings.render_settle_seconds
            if settle_seconds is None
            else settle_seconds
        )
        self.wait_ms = settings.render_wait_ms if wait_ms is None else wait_ms

    @property
    def binary_path(self) -> str | None:
        return resolve_agent_browser(self.binary)

    def is_available(self) -> bool:
        return self.binary_path is not None

    def _build_base_flags(self) -> list[str]:
        """Return either --cdp <url> or --profile <dir> (never both)."""
        if self.cdp_url:
            return ["--cdp", self.cdp_url]
        flags = ["--profile", str(self.profile_dir)]
        if Path("/usr/bin/chromium").exists():
            flags.extend(["--executable-path", "/usr/bin/chromium"])
        return flags

    async def _run_cli(
        self,
        *args: str,
        timeout_seconds: float | None = None,
        use_target_flags: bool = True,
    ) -> CommandOutput:
        exe = resolve_agent_browser(self.binary)
        if not exe:
            raise EngineUnavailableError(
                f"'{self.binary}' CLI was not found on PATH",
                tool="agent_browser",
            )

        cmd = [exe]
        if use_target_flags:
            cmd.extend(self._build_base_flags())
        cmd.extend(args)

        effective_timeout = float(
            self.timeout_seconds if timeout_seconds is None else timeout_seconds
        )
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(
                proc.communicate(), timeout=effective_timeout
            )
        except TimeoutError as exc:
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                await proc.wait()
            raise EngineExecutionError(
                f"agent-browser command timed out after {effective_timeout}s: {' '.join(args)}",
                tool="agent_browser",
            ) from exc

        stdout = stdout_b.decode("utf-8", errors="replace")
        stderr = stderr_b.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            detail = stderr.strip() or stdout.strip() or f"exit code {proc.returncode}"
            raise EngineExecutionError(
                f"agent-browser {' '.join(args[:2])} failed: {detail}",
                tool="agent_browser",
            )
        return CommandOutput(returncode=proc.returncode, stdout=stdout, stderr=stderr)

    async def _run_json(self, *args: str, timeout_seconds: float | None = None) -> Any:
        out = await self._run_cli(*args, "--json", timeout_seconds=timeout_seconds)
        return parse_cli_json(out.stdout)

    async def fetch(self, url: str) -> PageContent:
        """PageFetcher adapter delegating to fetch_page."""
        return await self.fetch_page(url)

    async def fetch_page(
        self,
        url: str,
        *,
        wait_for_selector: str | None = None,
        min_chars: int = 250,
    ) -> PageContent:
        if not self.is_available():
            raise EngineUnavailableError(
                f"'{self.binary}' CLI was not found on PATH",
                tool="agent_browser",
            )

        if self.cdp_url:
            return await self._fetch_page_unlocked(
                url, wait_for_selector=wait_for_selector, min_chars=min_chars
            )

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        lock = get_profile_lock(self.profile_dir)
        async with lock:
            return await self._fetch_page_unlocked(
                url, wait_for_selector=wait_for_selector, min_chars=min_chars
            )

    async def _fetch_page_unlocked(
        self,
        url: str,
        *,
        wait_for_selector: str | None,
        min_chars: int,
    ) -> PageContent:
        warnings: list[str] = []
        try:
            # 1. Abort heavy non-text assets to reduce latency.
            for rtype in ("image", "media", "font"):
                try:
                    await self._run_cli(
                        "network", "route", "*", "--resource-type", rtype, "--abort"
                    )
                except EngineExecutionError as exc:
                    warnings.append(f"resource block ({rtype}) skipped: {exc.message}")

            # 2. Navigate and wait for DOM content + rendered text.
            await self._run_cli("open", url)
            await self._run_cli("wait", "--load", "domcontentloaded")

            try:
                await self._run_cli(
                    "wait",
                    "--fn",
                    f"document.body && document.body.innerText.trim().length >= {int(min_chars)}",
                    timeout_seconds=float(self.settle_seconds),
                )
            except EngineExecutionError:
                logger.debug("%s produced thin text within settle budget", url)

            if wait_for_selector:
                await self._run_cli("wait", wait_for_selector)

            if self.wait_ms > 0:
                await asyncio.sleep(self.wait_ms / 1000.0)

            # 3. Expand truncated descriptions (e.g. LinkedIn "See more").
            try:
                snap_data = await self._run_json("snapshot", "-i")
                expand_ref = find_expand_ref(snap_data)
                if expand_ref:
                    await self._run_cli("click", expand_ref)
                    await asyncio.sleep(0.3)
            except EngineExecutionError as exc:
                warnings.append(f"expand-description check skipped: {exc.message}")

            # 4. Extract final URL, full DOM HTML, and visible body text.
            final_url_data = await self._run_json("get", "url")
            final_url = (
                final_url_data.get("url")
                if isinstance(final_url_data, dict)
                else str(final_url_data or url)
            ) or url

            html: str | None = None
            try:
                html_data = await self._run_json(
                    "eval", "document.documentElement.outerHTML"
                )
                if isinstance(html_data, dict):
                    html = html_data.get("result") or html_data.get("value")
                elif isinstance(html_data, str):
                    html = html_data
            except EngineExecutionError as exc:
                warnings.append(
                    f"DOM HTML eval failed, falling back to get text: {exc.message}"
                )

            text = ""
            if html:
                text = extract_text(html)

            # Also check `get text body` in case Shadow DOM / innerText captured more.
            try:
                text_data = await self._run_json("get", "text", "body")
                body_text = (
                    text_data.get("text")
                    if isinstance(text_data, dict)
                    else (str(text_data) if text_data else "")
                )
                if body_text and len(body_text.strip()) > len(text):
                    text = body_text.strip()
            except EngineExecutionError:
                pass

            return PageContent(
                url=url,
                final_url=final_url,
                status_code=200,
                html=html,
                text=text,
                warnings=warnings,
            )
        finally:
            try:
                await self._run_cli("close", timeout_seconds=5.0)
            except Exception:
                pass
