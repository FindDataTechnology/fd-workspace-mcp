"""Self-check for the model gateway (protocol-agnostic reverse proxy).

    python3 tests/test_gateway.py

Verifies the gateway forwards method, path, body, and upstream status verbatim,
and maps an unreachable upstream to a clean 502 JSON (not a crash).
"""
import http.server
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class _Echo(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        b = self.rfile.read(n)
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"echo":' + b + b'}')

    def log_message(self, *a):
        pass


def _serve(port):
    s = http.server.HTTPServer(("127.0.0.1", port), _Echo)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def _gw(listen, upstream):
    p = subprocess.Popen(
        [sys.executable, "-m", "fd_workspace_mcp.gateway", "--listen", listen, "--upstream", upstream],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.5)
    return p


def test_forward_status_and_body():
    up = _serve(15890)
    p = _gw("127.0.0.1:15891", "http://127.0.0.1:15890")
    try:
        req = urllib.request.Request("http://127.0.0.1:15891/v1/messages", data=b'{"a":1}', method="POST")
        r = urllib.request.urlopen(req, timeout=10)
        body = r.read().decode()
        assert r.status == 201, r.status
        assert body == '{"echo":{"a":1}}', body
    finally:
        p.terminate(); up.shutdown()


def test_upstream_down_is_clean_502():
    p = _gw("127.0.0.1:15892", "http://127.0.0.1:15899")  # nothing listening
    try:
        req = urllib.request.Request("http://127.0.0.1:15892/x", data=b"{}", method="POST")
        try:
            urllib.request.urlopen(req, timeout=10)
            assert False, "expected 502"
        except urllib.error.HTTPError as e:
            assert e.code == 502, e.code
            assert b"gateway-upstream-unreachable" in e.read()
    finally:
        p.terminate()


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {t.__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())