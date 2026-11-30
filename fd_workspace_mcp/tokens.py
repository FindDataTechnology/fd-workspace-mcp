"""Workspace tokens — bearer auth for the HTTP service, dependency-free.

A token authorizes one tenant (or `*` for platform-level). Format:

    wst_<base64url(payload_json)>.<base64url(hmac_sha256(secret,payload))>

payload = {"tenant": "<owner|*>", "exp": <unix|0>, "label": "..."}

The secret comes from FD_WORKSPACE_SECRET (service-side). The service verifies
signature + expiry + that the token's tenant matches the requested tenant.
Minting happens with the same secret (CLI `fd-workspace-service token mint`).

This keeps the base service usable without a full identity system, and is the
seam where a platform (runner service credential) can later be swapped in.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

PREFIX = "wst_"


def _secret() -> bytes:
    s = os.environ.get("FD_WORKSPACE_SECRET")
    if not s:
        raise RuntimeError("FD_WORKSPACE_SECRET not set (service auth secret)")
    return s.encode()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(payload: bytes, secret: bytes) -> str:
    return _b64(hmac.new(secret, payload, hashlib.sha256).digest())


def mint(tenant: str, *, ttl: float = 0, label: str = "") -> str:
    payload = {"tenant": tenant, "exp": int(time.time() + ttl) if ttl else 0, "label": label}
    raw = json.dumps(payload, separators=(",", ":")).encode()
    body = _b64(raw)
    return f"{PREFIX}{body}.{_sign(raw, _secret())}"


def verify(token: str) -> dict | None:
    """Return the payload if the token is valid and unexpired, else None."""
    if not token or not token.startswith(PREFIX):
        return None
    try:
        body, sig = token[len(PREFIX):].split(".", 1)
        raw = _unb64(body)
    except (ValueError, base64.binascii.Error):
        return None
    if not hmac.compare_digest(sig, _sign(raw, _secret())):
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    exp = payload.get("exp", 0)
    if exp and time.time() > exp:
        return None
    return payload


def authorizes(token: str, tenant: str | None) -> bool:
    """True if the token authorizes access to `tenant` (or is platform `*`)."""
    payload = verify(token)
    if not payload:
        return False
    t = payload.get("tenant")
    return t == "*" or (tenant is not None and t == tenant)