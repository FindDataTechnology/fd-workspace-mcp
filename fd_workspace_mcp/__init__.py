"""fd-workspace-mcp: collaborative dev workspace claims (POSIX atomic + lease)."""

from .core import ClaimResult, Workspace

__all__ = ["Workspace", "ClaimResult"]
__version__ = "0.7.0"
