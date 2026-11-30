"""fd-workspace CLI — the agent-facing surface.

Usage (runs locally or via ``ssh <host> fd-workspace ...`` so the claim
always lands on the host's own filesystem):

    fd-workspace [--root DIR] [--owner NAME] claim   <unit>
    fd-workspace ... renew   <unit>
    fd-workspace ... release <unit>
    fd-workspace ... status  <unit>
    fd-workspace ... sweep
    fd-workspace ... list

Exit codes for ``claim``: 0 = acquired, 1 = denied (already claimed).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from .core import Workspace


def _default_root() -> str:
    return os.environ.get("FD_WORKSPACE_ROOT") or os.getcwd()


def _default_owner() -> str:
    return os.environ.get("FD_WORKSPACE_OWNER") or os.environ.get("USER") or "unknown"


# Harnesses we probe for a health check before dispatching work to a machine.
_HARNESSES = ("claude", "codex", "qwen", "gemini", "opencode", "qoder")


def _probe_agents() -> dict:
    """Report which AI harnesses are actually runnable on this machine.

    Existence is not enough: a harness can be on PATH yet fail to spawn
    (e.g. a broken codex vendor binary -> ENOENT). We run `<name> --version`
    with a short timeout and report ok/fail with a hint.
    """
    import shutil
    import subprocess

    out = {}
    for name in _HARNESSES:
        path = shutil.which(name)
        if not path:
            out[name] = {"present": False}
            continue
        try:
            p = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=15)
            ok = p.returncode == 0
            ver = (p.stdout or p.stderr or "").strip().splitlines()
            out[name] = {"present": True, "ok": ok, "version": ver[0][:60] if ver else "",
                         "hint": "" if ok else "spawn failed — try reinstalling this harness"}
        except Exception as e:  # timeout / exec error
            out[name] = {"present": True, "ok": False, "hint": f"{type(e).__name__}: {e}"[:80]}
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="fd-workspace", description="collaborative dev workspace claims")
    p.add_argument("--root", default=_default_root(), help="workspace root (default: $FD_WORKSPACE_ROOT or cwd)")
    p.add_argument("--owner", default=_default_owner(), help="claim holder id (default: $FD_WORKSPACE_OWNER or $USER)")
    sub = p.add_subparsers(dest="cmd", required=True)

    for name in ("claim", "renew", "release", "status"):
        sp = sub.add_parser(name)
        sp.add_argument("unit")
    sp = sub.add_parser("sweep")
    sub.add_parser("list")
    sub.add_parser("doctor")
    sub.add_parser("agents")
    sp = sub.add_parser("snapshot")
    sp.add_argument("out", help="destination tar.gz path")
    sp = sub.add_parser("restore")
    sp.add_argument("src", help="source tar.gz path")

    args = p.parse_args(argv)
    ws = Workspace(args.root)

    if args.cmd == "agents":
        agents = _probe_agents()
        ok = [n for n, a in agents.items() if a.get("ok")]
        model = {
            "base_url": os.environ.get("ANTHROPIC_BASE_URL", ""),
            "note": "shared model endpoint; see skills/collab-dev-workspace/MODEL.md",
        }
        print(json.dumps({"runnable": ok, "model": model, "detail": agents}, ensure_ascii=False))
        return 0 if ok else 1

    if args.cmd == "claim":
        r = ws.claim(args.unit, args.owner)
        print(json.dumps({"ok": r.ok, "reason": r.reason, "unit": args.unit, "holder": r.holder}))
        return 0 if r.ok else 1
    if args.cmd == "renew":
        ok = ws.renew(args.unit, args.owner)
        print(json.dumps({"ok": ok, "unit": args.unit}))
        return 0 if ok else 1
    if args.cmd == "release":
        ok = ws.release(args.unit, args.owner)
        print(json.dumps({"ok": ok, "unit": args.unit}))
        return 0 if ok else 1
    if args.cmd == "status":
        print(json.dumps(ws.status(args.unit)))
        return 0
    if args.cmd == "sweep":
        print(json.dumps({"reclaimed": ws.sweep()}))
        return 0
    if args.cmd == "list":
        print(json.dumps(ws.list_claims()))
        return 0
    if args.cmd == "doctor":
        d = ws.doctor()
        print(json.dumps(d))
        return 0 if d["ok"] else 1
    if args.cmd == "snapshot":
        print(json.dumps({"snapshot": ws.snapshot(args.out)}))
        return 0
    if args.cmd == "restore":
        ws.restore(args.src)
        print(json.dumps({"restored": args.src}))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
