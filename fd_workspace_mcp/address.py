"""Workspace disk-address abstraction (openspec: shared-agent-workspace, D1).

A shared workspace is identified by the **address of its host disk**. Users do
not choose an "architecture"; they give an address and the system routes claims
to the right host. Three address types, one claim protocol:

    /local/path            local CLI (fd-workspace) owns the disk; claim = local mkdir
    user-host:port         a user-controlled host runs fd-workspace-service (HTTP)
    100.64.0.2:15730       (same as above — host:port, no scheme)
    http://host:port       explicit HTTP service
    ws://<platform>/<id>   platform-hosted volume; claim = platform fd-workspace-service

The atomic claim is ALWAYS resolved on the address's host. The address type only
changes *where the claim goes*, *who pays*, and *whether it works offline* —
never the claim semantics (atomic, TTL, tri-state, expired-reclaim).
"""
from __future__ import annotations

import os
from dataclasses import dataclass

LOCAL = "local"
REMOTE = "remote"   # user-hosted HTTP service
PLATFORM = "platform"


@dataclass(frozen=True)
class DiskAddress:
    raw: str
    kind: str          # one of LOCAL / REMOTE / PLATFORM
    root: str          # local path (LOCAL) or the workspace id/path on the host
    service_base: str  # "" for LOCAL; the fd-workspace-service base URL otherwise

    @property
    def offline(self) -> bool:
        """Only a local disk keeps accepting claims with no network."""
        return self.kind == LOCAL

    @property
    def paid_by(self) -> str:
        return {LOCAL: "self", REMOTE: "self", PLATFORM: "platform"}[self.kind]


def parse(address: str) -> DiskAddress:
    """Classify a workspace address. Raises ValueError on an unusable one.

    Never guesses an architecture the user did not name: an empty address, or an
    address that is neither a local path nor a host:port nor ws/http, is refused.
    """
    if not address or not isinstance(address, str):
        raise ValueError("workspace address is required")
    a = address.strip()
    if not a:
        raise ValueError("workspace address is required")

    low = a.lower()
    if low.startswith("ws://") or low.startswith("wss://"):
        # platform-hosted volume: ws://<platform>/<workspace-id>
        scheme, _, rest = a.partition("://")
        platform, _, wid = rest.partition("/")
        if not platform or not wid:
            raise ValueError(f"platform address must be ws://<platform>/<id>: {a!r}")
        return DiskAddress(raw=a, kind=PLATFORM, root=wid,
                           service_base=f"http://{platform}" if scheme == "ws" else f"https://{platform}")

    if low.startswith("http://") or low.startswith("https://"):
        # explicit HTTP service; path (if any) is the workspace root on that host
        base, _, path = a.partition("://")
        host, _, root = path.partition("/")
        if not host:
            raise ValueError(f"service address needs a host: {a!r}")
        return DiskAddress(raw=a, kind=REMOTE, root=("/" + root) if root else "/",
                           service_base=f"{base}://{host}")

    # host:port (user-hosted service) — a colon before any slash, no scheme
    head = a.split("/", 1)[0]
    if ":" in head and not a.startswith("/"):
        host, _, port = head.rpartition(":")
        if port.isdigit() and host:
            rest = a.split("/", 1)[1] if "/" in a else ""
            return DiskAddress(raw=a, kind=REMOTE, root=("/" + rest) if rest else "/",
                               service_base=f"http://{head}")

    # otherwise a local filesystem path (absolute or relative) — normalize it
    return DiskAddress(raw=a, kind=LOCAL, root=os.path.abspath(a), service_base="")


def same_disk(a: DiskAddress, b: DiskAddress) -> bool:
    """True if two members point at the same host disk (same kind + root + base)."""
    return a.kind == b.kind and a.root == b.root and a.service_base == b.service_base