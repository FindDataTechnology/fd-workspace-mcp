#!/bin/bash
# 通过 macOS 原生"管理员授权"弹窗执行 enable_smb_share.sh
# 作用：让用户在 GUI 弹窗里输密码（不用 TTY），以 root 跑真正的共享脚本。
set -euo pipefail
SELF_DIR="$(cd "$(dirname "$0")" && pwd)"
TARGET="$SELF_DIR/enable_smb_share.sh"
[[ -f "$TARGET" ]] || { echo "找不到 $TARGET" >&2; exit 1; }

# 把输出抓到临时文件，结束后打印
OUT="$(mktemp)"
osascript <<APPLESCRIPT 2>&1 | tee "$OUT"
do shell script "bash '$TARGET' > /tmp/fd_smb_enable.log 2>&1; echo EXIT=\$?; tail -40 /tmp/fd_smb_enable.log" with administrator privileges
APPLESCRIPT
echo "--- full log at /tmp/fd_smb_enable.log ---"
