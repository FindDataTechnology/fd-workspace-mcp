"""Workspace definition model (openspec: shared-agent-workspace, D1/D2).

A workspace a user creates is a small, validated record:

    { "root": "<address>", "members": ["cell-or-agent-id", ...] }

`root` is a disk address (address.parse). `members` are the agents/cells that
share the disk. This is the ONE model all three entries (壹座 / 谦面 / 萬星)
speak; each UI just fills it. Undeclared => no workspace (byte-identical to
before the capability).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import address as _addr


@dataclass(frozen=True)
class Workspace:
    root: str
    members: tuple[str, ...] = field(default_factory=tuple)

    @property
    def disk(self) -> _addr.DiskAddress:
        return _addr.parse(self.root)


def parse(definition: dict) -> Workspace:
    """Validate a `{root, members}` definition. Raises ValueError if unusable.

    Members are opaque ids today (cell id / agent id); we only require them
    non-empty, distinct strings. The disk address is validated by address.parse,
    so an invalid root is refused here rather than at claim time.
    """
    if not isinstance(definition, dict):
        raise ValueError("workspace definition must be an object")
    root = definition.get("root")
    if not isinstance(root, str) or not root.strip():
        raise ValueError("workspace.root (disk address) is required")
    _addr.parse(root)  # raises if the address is unusable — fail at define time, not claim time

    raw_members = definition.get("members") or []
    if not isinstance(raw_members, (list, tuple)):
        raise ValueError("workspace.members must be a list")
    members = []
    for m in raw_members:
        if not isinstance(m, str) or not m.strip():
            raise ValueError(f"workspace member must be a non-empty id: {m!r}")
        if m in members:
            raise ValueError(f"duplicate workspace member: {m!r}")
        members.append(m)
    return Workspace(root=root.strip(), members=tuple(members))


def is_declared(definition) -> bool:
    """A machine with no workspace declaration must behave byte-identically."""
    return isinstance(definition, dict) and bool(definition.get("root"))