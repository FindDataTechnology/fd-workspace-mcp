"""Service path parsing: URL-decoding happens before routing/safety checks."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fd_workspace_mcp.service import _parts
import fd_workspace_mcp.service as svc

# The platform forwards tenant/unit through encodeURIComponent.
assert _parts("/v1/tenants/aloadtree%40gmail.com/claim/u1") == [
    "v1", "tenants", "aloadtree@gmail.com", "claim", "u1",
]
assert _parts("/v1/tenants/acme/claim/u%2Fx")[-1] == "u/x"

# Decoding first means an encoded traversal is rejected, not resolved as a path.
svc._TENANT_ROOT = "/tmp/ws-test"
assert svc._root_for("..") is None
assert svc._root_for("a/b") is None
assert svc._root_for("aloadtree@gmail.com") == "/tmp/ws-test/aloadtree@gmail.com"
print("service path tests passed")
