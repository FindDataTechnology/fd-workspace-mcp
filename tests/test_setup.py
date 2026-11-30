"""Self-check for config + init/join (the user-facing setup path).

    python3 tests/test_setup.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _run(cfg, *args):
    env = dict(os.environ, FD_WORKSPACE_CONFIG=cfg)
    return subprocess.run(
        [sys.executable, "-m", "fd_workspace_mcp.cli", *args],
        capture_output=True, text=True, env=env,
    )


def test_init_creates_layout_and_config():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = os.path.join(tmp, "cfg.json")
        root = os.path.join(tmp, "ws")
        r = _run(cfg, "init", "--root", root, "--host", "10.0.0.9", "--upstream", "http://127.0.0.1:9000")
        assert r.returncode == 0, r.stderr
        out = json.loads(r.stdout)
        assert out["role"] == "host" and out["host"] == "10.0.0.9"
        assert os.path.isdir(os.path.join(root, "facts"))
        assert os.path.isdir(os.path.join(root, ".claims"))
        saved = json.loads(Path(cfg).read_text())
        assert saved["host"] == "10.0.0.9"
        assert out["model_env_anthropic"]["ANTHROPIC_BASE_URL"] == "http://10.0.0.9:15723"
        assert out["model_env_openai"]["OPENAI_BASE_URL"] == "http://10.0.0.9:15724/v1"


def test_join_requires_host():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = os.path.join(tmp, "cfg.json")
        r = _run(cfg, "join", "--root", "/x")  # no --host
        assert r.returncode == 1
        assert "needs --host" in json.loads(r.stdout)["error"]


def test_join_writes_peer_config():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = os.path.join(tmp, "cfg.json")
        r = _run(cfg, "join", "--host", "10.0.0.9", "--root", "/srv/p")
        assert r.returncode == 0, r.stderr
        out = json.loads(r.stdout)
        assert out["role"] == "peer"
        assert json.loads(Path(cfg).read_text())["host"] == "10.0.0.9"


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