"""Workspace configuration — the reusable, user-facing layer.

Everything that was hard-coded while dogfooding (host mesh address, claim port,
model gateway upstream) lives here, so any user can `fd-workspace init` on their
own machines and get the same system without editing source.

Config file: ${FD_WORKSPACE_CONFIG:-~/.fd-workspace/config.json}

    {
      "root": "/abs/path/project",          # the shared workspace disk
      "host": "100.64.0.2",                 # this host's mesh/reachable IP
      "claim_port": 15723,                  # model gateway (Anthropic)
      "openai_port": 15724,                 # model gateway (OpenAI-compatible)
      "anthropic_upstream": "http://127.0.0.1:15721",
      "openai_upstream": "http://192.168.1.3:32080"
    }
"""
from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULTS = {
    "root": "",
    "host": "127.0.0.1",
    "claim_port": 15723,
    "openai_port": 15724,
    "anthropic_upstream": "http://127.0.0.1:15721",
    "openai_upstream": "",
}


def config_path() -> Path:
    return Path(os.environ.get("FD_WORKSPACE_CONFIG") or (Path.home() / ".fd-workspace" / "config.json"))


def load() -> dict:
    p = config_path()
    cfg = dict(DEFAULTS)
    if p.exists():
        try:
            cfg.update(json.loads(p.read_text()))
        except (json.JSONDecodeError, OSError):
            pass
    return cfg


def save(cfg: dict) -> Path:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    return p


def model_env(cfg: dict, protocol: str = "anthropic") -> dict:
    """Environment a harness on a peer should use to reach the shared model."""
    host = cfg.get("host") or "127.0.0.1"
    if protocol == "openai":
        base = f"http://{host}:{cfg.get('openai_port', 15724)}/v1"
        return {"OPENAI_BASE_URL": base, "QWEN_OPENAI_BASE_URL": base}
    base = f"http://{host}:{cfg.get('claim_port', 15723)}"
    return {"ANTHROPIC_BASE_URL": base, "ANTHROPIC_AUTH_TOKEN": "PROXY_MANAGED"}
