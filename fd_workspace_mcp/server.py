"""Optional MCP surface for fd-workspace.

Exposes the same claim/lease operations as MCP tools for harnesses that
speak MCP. Import-guarded: the stdlib core and CLI work without the MCP SDK
installed. Configure via env: FD_WORKSPACE_ROOT, FD_WORKSPACE_OWNER.

Run:  fd-workspace-mcp   (or: python -m fd_workspace_mcp.server)
"""

from __future__ import annotations

import os

from .core import Workspace

ROOT = os.environ.get("FD_WORKSPACE_ROOT") or os.getcwd()
OWNER = os.environ.get("FD_WORKSPACE_OWNER") or os.environ.get("USER") or "unknown"


def _ws() -> Workspace:
    return Workspace(ROOT)


def claim(unit: str) -> dict:
    r = _ws().claim(unit, OWNER)
    return {"ok": r.ok, "reason": r.reason, "unit": unit, "holder": r.holder}


def renew(unit: str) -> dict:
    return {"ok": _ws().renew(unit, OWNER), "unit": unit}


def release(unit: str) -> dict:
    return {"ok": _ws().release(unit, OWNER), "unit": unit}


def status(unit: str) -> dict:
    return _ws().status(unit)


def sweep() -> dict:
    return {"reclaimed": _ws().sweep()}


def build():
    """Return a FastMCP server with the workspace tools registered."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as e:  # pragma: no cover - depends on env
        raise SystemExit(
            "MCP SDK not installed. Use the CLI (`fd-workspace ...`) instead, "
            "or `pip install mcp`."
        ) from e

    mcp = FastMCP("fd-workspace")
    for fn in (claim, renew, release, status, sweep):
        mcp.tool()(fn)
    return mcp


def main() -> None:  # pragma: no cover
    build().run()


if __name__ == "__main__":  # pragma: no cover
    main()
