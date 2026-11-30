#!/bin/bash
# fdmac — 在 Mac 上执行命令 / 认领工作区单元（windows/远端用）
# 环境变量：FDMAC_ROOT（工作区根，默认 finddata）、FDMAC_REPO、FDMAC_OWNER
MAC="chengsishi@100.64.0.2"
ROOT="${FDMAC_ROOT:-/Users/chengsishi/finddata}"
REPO="${FDMAC_REPO:-/Users/chengsishi/finddata/fd-workspace-mcp}"
OWNER="${FDMAC_OWNER:-windows-harness}"
cmd="$1"; shift || true
case "$cmd" in
  run)     ssh -o BatchMode=yes "$MAC" "cd '$ROOT' && $*" ;;
  claim|renew|release|status|list|doctor|agents)
           ssh -o BatchMode=yes "$MAC" "cd '$REPO' && python3 -m fd_workspace_mcp.cli --root '$ROOT' --owner '$OWNER' $cmd $*" ;;
  *) echo "usage: FDMAC_ROOT=/path fdmac run|claim|renew|release|status|list|doctor|agents ..." >&2; exit 2 ;;
esac
