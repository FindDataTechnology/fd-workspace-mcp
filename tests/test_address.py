"""Self-check for disk-address abstraction + workspace definition.

    python3 tests/test_address.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fd_workspace_mcp import address as A  # noqa: E402
from fd_workspace_mcp import workspace_def as W  # noqa: E402


def test_local_path():
    d = A.parse("/Users/me/proj")
    assert d.kind == A.LOCAL and d.offline and d.paid_by == "self" and d.service_base == ""


def test_relative_path_normalized_to_abs():
    d = A.parse("./proj")
    assert d.kind == A.LOCAL and d.root.startswith("/")


def test_host_port_is_remote():
    d = A.parse("100.64.0.2:15730")
    assert d.kind == A.REMOTE and not d.offline and d.service_base == "http://100.64.0.2:15730"
    assert d.paid_by == "self"


def test_host_port_with_path():
    d = A.parse("myhost:9000/srv/ws")
    assert d.kind == A.REMOTE and d.root == "/srv/ws" and d.service_base == "http://myhost:9000"


def test_platform_ws():
    d = A.parse("ws://platform.finddata/ws-123")
    assert d.kind == A.PLATFORM and d.root == "ws-123"
    assert d.service_base == "http://platform.finddata" and d.paid_by == "platform"


def test_http_explicit():
    d = A.parse("https://h.example/ws/a")
    assert d.kind == A.REMOTE and d.root == "/ws/a" and d.service_base == "https://h.example"


def test_bad_addresses_refused():
    for bad in ("", "   ", "ws://noid", "ws:///x"):
        try:
            A.parse(bad)
            assert False, f"expected ValueError for {bad!r}"
        except ValueError:
            pass


def test_three_kinds_same_semantics_marker():
    # all three parse to a DiskAddress with a claim route; the claim protocol
    # is the same — only kind/offline/payer differ.
    kinds = {A.parse("/x").kind, A.parse("h:1").kind, A.parse("ws://p/i").kind}
    assert kinds == {A.LOCAL, A.REMOTE, A.PLATFORM}
    assert A.parse("/x").offline and not A.parse("h:1").offline and not A.parse("ws://p/i").offline


def test_workspace_definition_parse():
    w = W.parse({"root": "/srv/ws", "members": ["cellA", "cellB"]})
    assert w.root == "/srv/ws" and w.members == ("cellA", "cellB")
    assert w.disk.kind == A.LOCAL


def test_workspace_definition_refuses_bad():
    for bad in ({}, {"root": ""}, {"root": "/x", "members": [""]},
                {"root": "/x", "members": ["a", "a"]}, {"root": "ws:///x"}):
        try:
            W.parse(bad)
            assert False, f"expected ValueError for {bad!r}"
        except ValueError:
            pass


def test_is_declared():
    assert W.is_declared({"root": "/x"}) is True
    assert W.is_declared({}) is False
    assert W.is_declared(None) is False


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