"""Self-check for the claim/lease engine. No pytest needed:

    python3 tests/test_claims.py

Covers the spec scenarios: concurrent claim (one wins), release frees,
expiry allows takeover, isolation by root, and tri-state status. Fails loudly
with a non-zero exit if any assertion breaks.
"""

import os
import sys
import time
from pathlib import Path
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fd_workspace_mcp.core import LEASE_TTL, STALL_AFTER, Workspace  # noqa: E402


def _age_out(ws: Workspace, unit: str, seconds_old: float) -> None:
    p = ws.claims / unit / "heartbeat"
    t = time.time() - seconds_old
    os.utime(p, (t, t))


def test_concurrent_claim_one_wins():
    with tempfile.TemporaryDirectory() as root:
        ws = Workspace(root)
        a = ws.claim("change-1", "agentA")
        b = ws.claim("change-1", "agentB")
        assert a.ok is True, a
        assert b.ok is False and b.reason == "claimed", b
        assert b.holder["owner"] == "agentA"


def test_release_frees():
    with tempfile.TemporaryDirectory() as root:
        ws = Workspace(root)
        assert ws.claim("u", "A").ok
        assert ws.release("u", "A") is True
        assert ws.status("u")["state"] == "released"
        assert ws.claim("u", "B").ok is True


def test_expiry_allows_takeover():
    with tempfile.TemporaryDirectory() as root:
        ws = Workspace(root)
        assert ws.claim("u", "A").ok
        _age_out(ws, "u", LEASE_TTL + 1)
        assert ws.status("u")["state"] == "dead"
        r = ws.claim("u", "B")
        assert r.ok is True, r
        assert ws.status("u")["holder"]["owner"] == "B"


def test_stalled_state():
    with tempfile.TemporaryDirectory() as root:
        ws = Workspace(root)
        assert ws.claim("u", "A").ok
        _age_out(ws, "u", STALL_AFTER + 1)
        assert ws.status("u")["state"] == "stalled"
        # still within TTL: another owner must be denied
        assert ws.claim("u", "B").ok is False


def test_isolation_by_root():
    with tempfile.TemporaryDirectory() as r1, tempfile.TemporaryDirectory() as r2:
        w1, w2 = Workspace(r1), Workspace(r2)
        assert w1.claim("u", "A").ok
        assert w2.status("u")["state"] == "released"  # cannot see other root's claim
        assert w2.claim("u", "B").ok is True


def test_sweep_reclaims_expired():
    with tempfile.TemporaryDirectory() as root:
        ws = Workspace(root)
        assert ws.claim("u", "A").ok
        _age_out(ws, "u", LEASE_TTL + 5)
        assert ws.sweep() == ["u"]
        assert ws.status("u")["state"] == "released"


def test_snapshot_restore_excludes_claims():
    import shutil
    with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as tmp:
        ws = Workspace(root)
        (ws.root / "facts").mkdir()
        (ws.root / "facts" / "a.md").write_text("hello")
        assert ws.claim("u", "A").ok  # creates .claims/u
        archive = str(Path(tmp) / "snap.tar.gz")
        ws.snapshot(archive)
        # wipe the workspace, then restore into a fresh root
        newroot = str(Path(tmp) / "restored")
        Workspace(newroot).restore(archive)
        assert (Path(newroot) / "facts" / "a.md").read_text() == "hello"
        assert not (Path(newroot) / ".claims").exists()  # no stale claims resurrected


def test_doctor_reports_health():
    with tempfile.TemporaryDirectory() as root:
        ws = Workspace(root)
        d = ws.doctor()
        assert d["ok"] is True and d["claims"] == 0 and d["expired"] == [], d
        assert ws.claim("u", "A").ok
        _age_out(ws, "u", LEASE_TTL + 1)  # leaves a dead claim lingering
        d2 = ws.doctor()
        assert d2["ok"] is False and d2["expired"] == ["u"], d2  # unhealthy until swept


def test_claim_rejects_empty_unit():
    with tempfile.TemporaryDirectory() as root:
        ws = Workspace(root)
        for bad in ("", "   ", "\t\n"):
            try:
                ws.claim(bad, "A")
            except ValueError as e:
                assert "invalid unit" in str(e), e
            else:
                raise AssertionError(f"claim({bad!r}) should raise ValueError")


def test_count_and_python_version():
    with tempfile.TemporaryDirectory() as root:
        ws = Workspace(root)
        assert ws.count() == 0
        assert ws.claim("a", "A").ok
        assert ws.claim("b", "B").ok
        assert ws.count() == 2
        d = ws.doctor()
        assert d.get("python_version")  # added by a collaborating agent (claude@cheap9)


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
