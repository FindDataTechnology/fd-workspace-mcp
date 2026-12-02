"""fd-workspace HTTP service — the deployable backend for the shared-workspace
capability (openspec: shared-agent-workspace in paas).

Thin stdlib HTTP layer over the proven `Workspace` core. Adds the two things a
multi-tenant platform backend needs that the CLI/MCP surfaces don't:

  * routing by tenant — each `owner` maps to its own workspace root, so tenants
    never see each other's disk or claims (spec: workspace isolation);
  * a network-reachable claim face — the platform (runner / fleet action)
    calls this over HTTP, but the atomic `mkdir` still executes on THIS host's
    local filesystem (spec: claim always resolves on the host).

Routes (all JSON; `owner` + `unit` in the path where applicable):

    POST /v1/tenants/<owner>/claim/<unit>     {holder}      -> {ok, reason, holder}
    POST /v1/tenants/<owner>/renew/<unit>     {holder}      -> {ok}
    POST /v1/tenants/<owner>/release/<unit>   {holder}      -> {ok}
    GET  /v1/tenants/<owner>/status/<unit>                 -> {state, holder, age}
    GET  /v1/tenants/<owner>/claims                        -> [status...]
    POST /v1/tenants/<owner>/sweep                         -> {reclaimed: [...]}
    GET  /v1/tenants/<owner>/doctor                        -> doctor dict
    GET  /healthz

Single-tenant convenience: if `--single <root>` is given, `/v1/claim/<unit>`
etc. (no tenant segment) operate on that root — for BYO machines that run one
workspace.

    fd-workspace-service --listen 0.0.0.0:15730 --tenants /var/fd-workspaces
    fd-workspace-service --listen 127.0.0.1:15730 --single /path/to/ws
"""
from __future__ import annotations

import argparse
import json
import os
import socketserver
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler

from .core import Workspace
from . import tokens as _tokens

_TENANT_ROOT = ""
_SINGLE = ""
_AUTH = False  # enforce bearer tokens when FD_WORKSPACE_SECRET is set


def _authorized(handler, owner: str | None) -> bool:
    """Auth gate. Disabled (always true) unless FD_WORKSPACE_SECRET is set."""
    if not _AUTH:
        return True
    hdr = handler.headers.get("Authorization") or ""
    token = hdr[7:].strip() if hdr.startswith("Bearer ") else ""
    return _tokens.authorizes(token, owner)


def _root_for(owner: str | None) -> str | None:
    if _SINGLE:
        return _SINGLE
    if not owner or not _TENANT_ROOT:
        return None
    # one directory per tenant; reject path-y owners
    if "/" in owner or owner in (".", "..") or owner.startswith("."):
        return None
    return os.path.join(_TENANT_ROOT, owner)


def _body(raw: bytes) -> dict:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def _parts(path: str) -> list[str]:
    # URL-decode before routing so a tenant forwarded as `alice%40example.com`
    # addresses `alice@example.com` on disk (the platform encodes the segment).
    # Decoding first also means the safety checks (/ and .. rejection) run on
    # the real value, not its escaped form.
    return [urllib.parse.unquote(p) for p in urllib.parse.urlparse(path).path.split("/") if p]


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _parts(self):
        return _parts(self.path)

    def _route(self, method: str):
        parts = self._parts()
        if parts == ["healthz"]:
            return self._send(200, {"status": "ok"})

        owner = None
        # /v1/tenants/<owner>/<action>/<unit>   or   /v1/<action>/<unit> (single)
        if len(parts) >= 3 and parts[0] == "v1" and parts[1] == "tenants":
            owner, action, rest = parts[2], parts[3] if len(parts) > 3 else None, parts[4:]
        elif len(parts) >= 2 and parts[0] == "v1":
            action, rest = parts[1], parts[2:]
        else:
            return self._send(404, {"error": "not found"})

        root = _root_for(owner)
        if not root:
            return self._send(400, {"error": "unknown tenant" if not _SINGLE else "no workspace"})
        if not _authorized(self, owner):
            return self._send(401, {"error": "unauthorized"})
        ws = Workspace(root)
        body = _body(self.rfile.read(int(self.headers.get("Content-Length") or 0)))

        try:
            if action == "claims" and method == "GET" and not rest:
                return self._send(200, ws.list_claims())
            if action == "sweep" and method == "POST":
                return self._send(200, {"reclaimed": ws.sweep()})
            if action == "doctor" and method == "GET":
                d = ws.doctor()
                return self._send(200 if d.get("ok") else 503, d)
            if not rest:
                return self._send(404, {"error": "missing unit"})
            unit, holder = rest[0], body.get("holder", "")

            if action == "claim" and method == "POST":
                if not holder:
                    return self._send(400, {"error": "holder required"})
                r = ws.claim(unit, holder)
                return self._send(200 if r.ok else 409,
                                  {"ok": r.ok, "reason": r.reason, "unit": unit, "holder": r.holder})
            if action == "renew" and method == "POST":
                return self._send(200, {"ok": ws.renew(unit, holder), "unit": unit})
            if action == "release" and method == "POST":
                return self._send(200, {"ok": ws.release(unit, holder), "unit": unit})
            if action == "status" and method == "GET":
                return self._send(200, ws.status(unit))
            return self._send(404, {"error": "bad action"})
        except ValueError as e:  # invalid unit name from _safe_unit
            return self._send(400, {"error": str(e)})

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def log_message(self, *a):
        pass


class _S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main(argv=None) -> int:
    global _TENANT_ROOT, _SINGLE, _AUTH
    argv = list(sys.argv[1:] if argv is None else argv)
    # token minting subcommand
    if argv and argv[0] == "token" and len(argv) >= 2 and argv[1] == "mint":
        ap = argparse.ArgumentParser(prog="fd-workspace-service token mint")
        ap.add_argument("--tenant", required=True)
        ap.add_argument("--ttl", type=float, default=0, help="seconds (0 = no expiry)")
        ap.add_argument("--label", default="")
        a = ap.parse_args(argv[2:])
        print(_tokens.mint(a.tenant, ttl=a.ttl, label=a.label))
        return 0

    ap = argparse.ArgumentParser(prog="fd-workspace-service")
    ap.add_argument("--listen", default="0.0.0.0:15730", help="host:port")
    ap.add_argument("--tenants", default="", help="root dir holding one subdir per tenant")
    ap.add_argument("--single", default="", help="serve exactly one workspace root (BYO)")
    a = ap.parse_args(argv)
    if not a.tenants and not a.single:
        ap.error("give --tenants <dir> or --single <root>")
    _TENANT_ROOT = os.path.abspath(a.tenants) if a.tenants else ""
    _SINGLE = os.path.abspath(a.single) if a.single else ""
    _AUTH = bool(os.environ.get("FD_WORKSPACE_SECRET"))
    if _TENANT_ROOT:
        os.makedirs(_TENANT_ROOT, exist_ok=True)
    host, _, port = a.listen.rpartition(":")
    srv = _S((host or "0.0.0.0", int(port)), Handler)
    print(f"[fd-workspace-service] {host}:{port} tenants={_TENANT_ROOT or '-'} single={_SINGLE or '-'} auth={'on' if _AUTH else 'off'}",
          flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())