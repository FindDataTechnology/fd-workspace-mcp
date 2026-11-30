"""fd-workspace-mcp — collaborative dev workspace claim/lease engine.

POSIX-atomic claims on a shared workspace root. The claim is an atomic
``mkdir`` under ``<root>/.claims/<unit>/``; the lease is a heartbeat file
refreshed by ``renew``; expiry lets another participant take over.

Stdlib only. No network, no DB. Works locally, and the same file logic runs
when invoked on the host over ``ssh`` (claim always lands on the host's own
filesystem — see design D1).
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

# Lease constants — declared here (not scattered), overridable via env.
HEARTBEAT_INTERVAL = float(os.environ.get("FD_WORKSPACE_HEARTBEAT", 30))
LEASE_TTL = float(os.environ.get("FD_WORKSPACE_LEASE_TTL", 300))
STALL_AFTER = float(os.environ.get("FD_WORKSPACE_STALL_AFTER", 120))
assert LEASE_TTL > HEARTBEAT_INTERVAL, "lease TTL must exceed heartbeat interval"

OWNER_FILE = "owner.json"
HEARTBEAT_FILE = "heartbeat"
GRAVEYARD = ".graveyard"


def _safe_unit(unit: str) -> str:
    u = unit.strip().strip("/")
    if not u or "/" in u or u in (".", "..") or u.startswith("."):
        raise ValueError(f"invalid unit: {unit!r}")
    return u


@dataclass
class ClaimResult:
    ok: bool
    reason: str
    holder: dict | None = None


class Workspace:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.claims = self.root / ".claims"

    # --- internal helpers -------------------------------------------------
    def _unit_dir(self, unit: str) -> Path:
        return self.claims / _safe_unit(unit)

    def _age(self, unit: str) -> float:
        hb = self._unit_dir(unit) / HEARTBEAT_FILE
        try:
            return time.time() - hb.stat().st_mtime
        except FileNotFoundError:
            return float("inf")

    def _read_owner(self, unit: str) -> dict | None:
        try:
            return json.loads((self._unit_dir(unit) / OWNER_FILE).read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return None

    def _write_owner(self, unit: str, owner: str) -> None:
        d = self._unit_dir(unit)
        (d / OWNER_FILE).write_text(
            json.dumps({"owner": owner, "since": time.time()}), encoding="utf-8"
        )
        (d / HEARTBEAT_FILE).write_text("", encoding="utf-8")

    def _steal(self, unit: str) -> None:
        """Atomically move an expired claim aside so we can mkdir fresh.

        ``rename`` is atomic; losers of the race fall through to ``mkdir``,
        which is the single authoritative arbitration point.
        """
        grave = self.claims / GRAVEYARD
        grave.mkdir(parents=True, exist_ok=True)
        try:
            os.rename(self._unit_dir(unit), grave / f"{unit}.{time.time_ns()}")
        except FileNotFoundError:
            pass  # someone else already stole it; mkdir will settle it

    # --- public API -------------------------------------------------------
    def claim(self, unit: str, owner: str) -> ClaimResult:
        _safe_unit(unit)  # validate before any filesystem side effect
        self.claims.mkdir(parents=True, exist_ok=True)
        d = self._unit_dir(unit)
        try:
            d.mkdir()  # atomic: exactly one creator wins
        except FileExistsError:
            if self._age(unit) > LEASE_TTL:
                self._steal(unit)
                try:
                    d.mkdir()
                except FileExistsError:
                    return ClaimResult(False, "claimed", self._read_owner(unit))
            else:
                return ClaimResult(False, "claimed", self._read_owner(unit))
        self._write_owner(unit, owner)
        return ClaimResult(True, "acquired", {"owner": owner})

    def renew(self, unit: str, owner: str) -> bool:
        cur = self._read_owner(unit)
        if not cur or cur.get("owner") != owner:
            return False
        (self._unit_dir(unit) / HEARTBEAT_FILE).write_text("", encoding="utf-8")
        return True

    def release(self, unit: str, owner: str) -> bool:
        cur = self._read_owner(unit)
        if not cur or cur.get("owner") != owner:
            return False
        shutil.rmtree(self._unit_dir(unit), ignore_errors=True)
        return True

    def status(self, unit: str) -> dict:
        d = self._unit_dir(unit)
        if not d.exists():
            return {"unit": unit, "state": "released"}
        age = self._age(unit)
        if age > LEASE_TTL:
            state = "dead"
        elif age > STALL_AFTER:
            state = "stalled"
        else:
            state = "running"
        return {"unit": unit, "state": state, "age": round(age, 1), "holder": self._read_owner(unit)}

    def sweep(self) -> list[str]:
        if not self.claims.exists():
            return []
        reclaimed = []
        for d in self.claims.iterdir():
            if not d.is_dir() or d.name == GRAVEYARD:
                continue
            unit = d.name
            if self._age(unit) > LEASE_TTL:
                self._steal(unit)
                reclaimed.append(unit)
        return reclaimed

    def list_claims(self) -> list[dict]:
        if not self.claims.exists():
            return []
        return [
            self.status(d.name)
            for d in sorted(self.claims.iterdir())
            if d.is_dir() and d.name != GRAVEYARD
        ]

    def count(self) -> int:
        return len(self.list_claims())

    # --- health ----------------------------------------------------------
    def doctor(self) -> dict:
        """Workspace health snapshot for operators/harnesses."""
        claims = self.list_claims()
        expired = [c["unit"] for c in claims if c["state"] == "dead"]
        writable = os.access(self.root if self.root.exists() else self.root.parent, os.W_OK)
        healthy = self.root.exists() and writable and not expired
        return {
            "ok": healthy,
            "root": str(self.root),
            "root_exists": self.root.exists(),
            "writable": writable,
            "claims": len(claims),
            "expired": expired,
            "python_version": platform.python_version(),
            "config": {
                "heartbeat": float(os.environ.get("FD_WORKSPACE_HEARTBEAT", HEARTBEAT_INTERVAL)),
                "lease_ttl": float(os.environ.get("FD_WORKSPACE_LEASE_TTL", LEASE_TTL)),
                "stall_after": float(os.environ.get("FD_WORKSPACE_STALL_AFTER", STALL_AFTER)),
            },
        }

    # --- snapshot / restore (host rebuild) -------------------------------
    # Leases (.claims) are deliberately excluded: a restored host must not
    # resurrect stale claims (spec: "恢复后认领不残留").
    def snapshot(self, dest: str | Path) -> str:
        import tarfile

        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)

        def _skip(ti):
            return None if ti.name.split("/", 1)[-1].startswith(".claims") else ti

        with tarfile.open(dest, "w:gz") as tar:
            for child in sorted(self.root.iterdir()):
                if child.name == ".claims":
                    continue
                tar.add(child, arcname=child.name, filter=_skip)
        return str(dest)

    def restore(self, src: str | Path) -> None:
        import tarfile

        self.root.mkdir(parents=True, exist_ok=True)
        with tarfile.open(src, "r:gz") as tar:
            # `filter=` keeps extraction safe but only exists on Python >=3.11.4;
            # fall back to a manual safety check on older interpreters.
            try:
                tar.extractall(self.root, filter="data")
            except TypeError:
                safe = [m for m in tar.getmembers()
                        if not (m.name.startswith("/") or ".." in Path(m.name).parts)]
                tar.extractall(self.root, members=safe)
