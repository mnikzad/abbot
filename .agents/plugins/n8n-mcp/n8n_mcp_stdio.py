"""Stdio-to-Streamable-HTTP bridge for the local n8n MCP server.

Loads ``N8N_MCP_AUTH_TOKEN`` from the environment or the repository ``.env``
file so any MCP client (Antigravity, Cursor, Claude Code) can connect without
relying on client-specific ``${env:...}`` interpolation.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_URL = "http://localhost:5678/mcp-server/http"
REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_token() -> str:
    if token := os.environ.get("N8N_MCP_AUTH_TOKEN", "").strip():
        return token
    env_file = REPO_ROOT / ".env"
    if env_file.is_file():
        for raw_line in env_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or not line.startswith("N8N_MCP_AUTH_TOKEN="):
                continue
            val = line.split("=", 1)[1].strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                val = val[1:-1]
            if val:
                return val
    raise RuntimeError("N8N_MCP_AUTH_TOKEN not set in environment or .env")


def _emit(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _forward_response(raw_body: str, content_type: str) -> None:
    if "text/event-stream" in content_type or "\ndata:" in f"\n{raw_body}":
        for line in raw_body.splitlines():
            if not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if chunk:
                _emit(json.loads(chunk))
        return
    if raw_body.strip():
        _emit(json.loads(raw_body))


def main() -> int:
    url = os.environ.get("N8N_MCP_URL", DEFAULT_URL)
    token = _load_token()
    session_id: str | None = None

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        message = json.loads(line)
        req_id = message.get("id")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token}",
        }
        if session_id:
            headers["mcp-session-id"] = session_id

        req = urllib.request.Request(
            url,
            data=json.dumps(message).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                session_id = resp.headers.get("mcp-session-id") or session_id
                content_type = resp.headers.get("Content-Type", "")
                body = resp.read().decode("utf-8")
            if body.strip():
                _forward_response(body, content_type)
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            if req_id is not None:
                _emit(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32000, "message": f"HTTP {exc.code}: {err_body}"},
                    }
                )
        except Exception as exc:
            if req_id is not None:
                _emit(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32000, "message": str(exc)},
                    }
                )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
