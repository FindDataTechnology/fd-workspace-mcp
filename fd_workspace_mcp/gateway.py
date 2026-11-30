#!/usr/bin/env python3
"""fd-workspace model gateway — expose the host's local model proxy over the mesh.

Problem it solves: each machine's AI harness is configured to talk to a model
endpoint that only that machine can reach (127.0.0.1 / LAN). On a multi-machine
collaboration there is no shared reachable doorway, so "same base url + key"
is impossible. This gateway is that doorway: it listens on the host's mesh IP
and forwards to the local model proxy, so every collaborator uses ONE base URL.

    fd-workspace-gateway --listen 100.64.0.2:15722 --upstream http://127.0.0.1:15721

Protocol-agnostic: it forwards verbatim (GET/POST/...), headers and body, so it
works for any harness protocol (/v1/messages, /v1/chat/completions, ...).
"""
from __future__ import annotations

import argparse
import http.server
import socketserver
import urllib.error
import urllib.request

_HOP = {"host", "content-length", "connection", "transfer-encoding", "content-encoding"}


def make_handler(upstream: str):
    class H(http.server.BaseHTTPRequestHandler):
        def _proxy(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else None
            req = urllib.request.Request(upstream + self.path, data=body, method=self.command)
            for k, v in self.headers.items():
                if k.lower() not in _HOP:
                    req.add_header(k, v)
            try:
                r = urllib.request.urlopen(req, timeout=120)
            except urllib.error.HTTPError as e:  # forward upstream's real status
                r = e
            except Exception as e:  # upstream down
                msg = f'{{"error":"gateway-upstream-unreachable","detail":"{e}"}}'.encode()
                self.send_response(502)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(msg)))
                self.end_headers()
                self.wfile.write(msg)
                return
            data = r.read()
            self.send_response(r.status)
            for k, v in r.headers.items():
                if k.lower() not in _HOP:
                    self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _proxy

        def log_message(self, *a):
            pass

    return H


class _S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main(argv=None) -> int:
    from . import config as _cfg

    cfg = _cfg.load()
    ap = argparse.ArgumentParser(prog="fd-workspace-gateway")
    ap.add_argument("--listen", default=None,
                    help="host:port to listen on (default from config: <host>:<claim_port>)")
    ap.add_argument("--upstream", default=None,
                    help="local model proxy to forward to (default from config)")
    ap.add_argument("--openai", action="store_true",
                    help="use the OpenAI-compatible port/upstream from config instead")
    a = ap.parse_args(argv)

    if a.openai:
        listen = a.listen or f"{cfg['host']}:{cfg['openai_port']}"
        upstream = a.upstream or cfg.get("openai_upstream") or ""
    else:
        listen = a.listen or f"{cfg['host']}:{cfg['claim_port']}"
        upstream = a.upstream or cfg.get("anthropic_upstream")
    if not upstream:
        ap.error("no upstream configured; pass --upstream or set it in fd-workspace init")

    host, _, port = listen.rpartition(":")
    srv = _S((host or "0.0.0.0", int(port)), make_handler(upstream))
    print(f"[fd-workspace-gateway] {host}:{port} -> {upstream}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
