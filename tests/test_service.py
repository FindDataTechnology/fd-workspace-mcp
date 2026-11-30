"""Self-check for the HTTP service (spec: shared-agent-workspace scenarios).

    python3 tests/test_service.py

Runs a real service process and asserts over HTTP: concurrent claim (one wins),
tenant isolation (owners can't see each other), release, and status.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _start(mode, root, port):
    p = subprocess.Popen(
        [sys.executable, "-m", "fd_workspace_mcp.service", "--listen", f"127.0.0.1:{port}",
         mode, root],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.5)
    return p


def _call(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        r = urllib.request.urlopen(req, timeout=10)
        return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_single_concurrent_claim():
    with tempfile.TemporaryDirectory() as root:
        p = _start("--single", root, 15901)
        try:
            base = "http://127.0.0.1:15901/v1"
            s1, b1 = _call("POST", f"{base}/claim/u", {"holder": "a"})
            s2, b2 = _call("POST", f"{base}/claim/u", {"holder": "b"})
            assert s1 == 200 and b1["ok"] is True, (s1, b1)
            assert s2 == 409 and b2["ok"] is False and b2["holder"]["owner"] == "a", (s2, b2)
        finally:
            p.terminate()


def test_tenant_isolation():
    with tempfile.TemporaryDirectory() as tenants:
        p = _start("--tenants", tenants, 15902)
        try:
            b = "http://127.0.0.1:15902/v1/tenants"
            s1, _ = _call("POST", f"{b}/alice/claim/u", {"holder": "x"})
            # bob's identical unit is a different workspace — must be free
            s2, r2 = _call("POST", f"{b}/bob/claim/u", {"holder": "y"})
            assert s1 == 200, s1
            assert s2 == 200 and r2["ok"] is True, (s2, r2)
            # alice status still shows her holder
            _, st = _call("GET", f"{b}/alice/status/u")
            assert st["holder"]["owner"] == "x"
        finally:
            p.terminate()


def test_release_and_healthz():
    with tempfile.TemporaryDirectory() as root:
        p = _start("--single", root, 15903)
        try:
            s, _ = _call("GET", "http://127.0.0.1:15903/healthz")
            assert s == 200
            base = "http://127.0.0.1:15903/v1"
            assert _call("POST", f"{base}/claim/u", {"holder": "a"})[0] == 200
            _, rel = _call("POST", f"{base}/release/u", {"holder": "a"})
            assert rel["ok"] is True
            assert _call("POST", f"{base}/claim/u", {"holder": "b"})[0] == 200
        finally:
            p.terminate()


def _start_env(mode, root, port, secret=""):
    env = dict(os.environ)
    if secret:
        env["FD_WORKSPACE_SECRET"] = secret
    p = subprocess.Popen(
        [sys.executable, "-m", "fd_workspace_mcp.service", "--listen", f"127.0.0.1:{port}", mode, root],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
    )
    time.sleep(1.5)
    return p


def _mint(tenant, secret):
    env = dict(os.environ, FD_WORKSPACE_SECRET=secret)
    return subprocess.run([sys.executable, "-m", "fd_workspace_mcp.service", "token", "mint", "--tenant", tenant],
                          capture_output=True, text=True, env=env).stdout.strip()


def _call_tok(url, token=None, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        r = urllib.request.urlopen(req, timeout=10)
        return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_auth_gate():
    secret = "testsecret123"
    with tempfile.TemporaryDirectory() as tenants:
        p = _start_env("--tenants", tenants, 15904, secret)
        try:
            base = "http://127.0.0.1:15904/v1/tenants"
            ta, tb, ts = _mint("alice", secret), _mint("bob", secret), _mint("*", secret)
            assert _call_tok(f"{base}/alice/claim/u", None, {"holder": "x"}) == 401  # no token
            assert _call_tok(f"{base}/alice/claim/u", tb, {"holder": "x"}) == 401   # wrong tenant
            assert _call_tok(f"{base}/alice/claim/u", ta, {"holder": "x"}) == 200   # right tenant
            assert _call_tok(f"{base}/bob/claim/u", ts, {"holder": "y"}) == 200     # platform *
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