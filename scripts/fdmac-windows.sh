#!/bin/bash
# fdmac — 在 Mac 上执行命令 / 认领工作区单元（windows 侧用）
MAC="chengsishi@100.64.0.2"
ROOT="/Users/chengsishi/finddata"
REPO="$ROOT/fd-workspace-mcp"
OWNER="${FDMAC_OWNER:-windows-harness}"
cmd="$1"; shift || true
case "$cmd" in
  run)     ssh -o BatchMode=yes "$MAC" "cd '$ROOT' && $*" ;;
  claim|renew|release|status|list|doctor)
           ssh -o BatchMode=yes "$MAC" "cd '$REPO' && python3 -m fd_workspace_mcp.cli --root '$ROOT' --owner '$OWNER' $cmd $*" ;;
  *) echo "usage: fdmac run|claim|renew|release|status|list|doctor ..." >&2; exit 2 ;;
esac
