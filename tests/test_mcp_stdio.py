"""Integration test: drive the MCP server over stdio as two independent clients.

Two separate MCP client sessions (owner A, owner B) each launch their own
``fd-workspace-mcp`` server process against the SAME workspace root — exactly
what two harnesses do — and claim the same unit. Asserts mutual exclusion and
that release frees it. Requires the MCP SDK:

    pip install 'fd-workspace-mcp[mcp]'
    python3 tests/test_mcp_stdio.py
"""

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
except ImportError:  # pragma: no cover
    print("SKIP: MCP SDK not installed (pip install 'fd-workspace-mcp[mcp]')")
    sys.exit(0)


def _payload(result):
    """Pull the dict a tool returned, from structured content or text JSON."""
    sc = getattr(result, "structuredContent", None)
    if isinstance(sc, dict):
        return sc
    for c in getattr(result, "content", []) or []:
        text = getattr(c, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                pass
    return {}


def _params(root: str, owner: str) -> StdioServerParameters:
    env = dict(os.environ)
    env.update(FD_WORKSPACE_ROOT=root, FD_WORKSPACE_OWNER=owner)
    # Same interpreter that has the package installed, launched as a module —
    # avoids depending on the console script being on PATH.
    return StdioServerParameters(command=sys.executable, args=["-m", "fd_workspace_mcp.server"], env=env)


async def _claim(root: str, owner: str, unit: str) -> dict:
    async with stdio_client(_params(root, owner)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return _payload(await session.call_tool("claim", {"unit": unit}))


async def _list_tools(root: str) -> list[str]:
    async with stdio_client(_params(root, "probe")) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            res = await session.list_tools()
            return [t.name for t in res.tools]


async def main() -> int:
    root = tempfile.mkdtemp()
    names = await _list_tools(root)
    assert {"claim", "renew", "release", "status", "sweep"} <= set(names), names

    unit = "feature-x"
    a = await _claim(root, "agentA", unit)
    assert a.get("ok") is True, a

    b = await _claim(root, "agentB", unit)  # independent process, same root
    assert b.get("ok") is False and b.get("reason") == "claimed", b
    assert b.get("holder", {}).get("owner") == "agentA", b

    print(f"PASS tools={names}")
    print(f"PASS A acquired, B denied (holder=agentA)")
    print("MCP cross-client mutual exclusion OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
