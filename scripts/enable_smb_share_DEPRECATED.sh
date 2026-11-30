#!/bin/bash
# ⚠️ DEPRECATED（2026-11-30）：在 macOS 26.5 上实测 SMB 口令认证被拒
#   (gss_accept_sec_context 失败 → STATUS_LOGON_FAILURE)，且 dscl 手造账户
#   在 SIP 下无法删除。Windows 协作者请用 scripts/fdmac-windows.sh（ssh 远程执行）。
#   保留此文件仅供其他 macOS 版本参考。
# 在 Mac 上开通 SMB 共享（collab-dev-workspace）
# 用法：sudo bash /Users/chengsishi/finddata/fd-workspace-mcp/scripts/enable_smb_share.sh
# 作用：建 SMB 专用账户 + 共享找 /Users/chengsishi/finddata + 起 smbd + 放行防火墙
set -uo pipefail

SHARE_PATH="/Users/chengsishi/finddata"
SHARE_NAME="finddata"
SMB_USER="fdsmb"
CRED_FILE="/Users/chengsishi/finddata/secrets/smb-fdsmb.env"
ACL_RULE="$SMB_USER allow read,write,delete,add_file,add_subdirectory,file_inherit,directory_inherit"

if [[ $EUID -ne 0 ]]; then echo "需要 root：sudo bash $0" >&2; exit 1; fi
[[ -d "$SHARE_PATH" ]] || { echo "目录不存在: $SHARE_PATH" >&2; exit 1; }

echo "== 1) SMB 专用账户 $SMB_USER =="
if dscl . -read "/Users/$SMB_USER" >/dev/null 2>&1; then
  echo "  已存在，复用（凭据见 $CRED_FILE）"
else
  PW=$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 24)
  NEWID=$(( $(dscl . -list /Users UniqueID | awk '{print $2}' | sort -n | tail -1) + 1 ))
  dscl . -create "/Users/$SMB_USER" || exit 1
  dscl . -create "/Users/$SMB_USER" RealName "fd share user"
  dscl . -create "/Users/$SMB_USER" UniqueID "$NEWID"
  dscl . -create "/Users/$SMB_USER" PrimaryGroupID 20
  dscl . -create "/Users/$SMB_USER" NFSHomeDirectory /var/empty
  dscl . -create "/Users/$SMB_USER" UserShell /usr/bin/false
  dscl . -passwd "/Users/$SMB_USER" "$PW" || exit 1
  mkdir -p "$(dirname "$CRED_FILE")"
  ( umask 077; printf 'SMB_HOST=100.64.0.2\nSMB_USER=%s\nSMB_PASS=%s\nSMB_SHARE=%s\n' \
      "$SMB_USER" "$PW" "$SHARE_NAME" > "$CRED_FILE" )
  chown chengsishi "$CRED_FILE" 2>/dev/null
  chmod 600 "$CRED_FILE"
  echo "  新账户已建，凭据写入 $CRED_FILE"
fi

# SMB 认证必需：dscl 建的账户默认没有 SMB 凭据（AuthenticationAuthority）
# 也无主目录。补 FamilyID 并确保密码能从 SMB 侧验证。
dscl . -create "/Users/$SMB_USER" FamilyID "$(dscl . -read /Users/$SMB_USER UniqueID | awk '{print $2}')" 2>/dev/null
echo -n "  密码源: "
if [[ -f "$CRED_FILE" ]]; then
  # shellcheck disable=SC1090
  . "$CRED_FILE"
  dscl . -passwd "/Users/$SMB_USER" "$SMB_PASS" 2>/dev/null
  echo "复用 $CRED_FILE 的密码并重设到账户"
else
  echo "缺失凭据文件" >&2; exit 1
fi
echo -n "  AuthenticationAuthority: "
dscl . -read "/Users/$SMB_USER" AuthenticationAuthority 2>/dev/null | tr '\n' ' ' | sed 's/  */ /g' | cut -c1-160
echo

echo "== 2) 目录 ACL（继承，幂等）=="
if ls -lde "$SHARE_PATH" 2>/dev/null | grep -q "$SMB_USER"; then
  echo "  ACL 已存在，跳过"
else
  echo "  正在递归加 ACL（25G 树，可能几分钟）..."
  chmod -R +a "$ACL_RULE" "$SHARE_PATH" 2>/dev/null
  echo "  done"
fi
ls -lde "$SHARE_PATH" | grep -E "$SMB_USER|^drwx" | head -3

echo "== 3) 共享点 =="
if sharing -l 2>/dev/null | grep -q "path:.*$SHARE_PATH"; then
  echo "  已存在"
else
  sharing -a "$SHARE_PATH" -n "$SHARE_NAME" -s 001 -g 000 && echo "  已添加 $SHARE_NAME -> $SHARE_PATH"
fi
sharing -l 2>/dev/null | grep -A4 "path:.*$SHARE_PATH" | head -6

echo "== 4) 启动 smbd =="
launchctl enable system/com.apple.smbd 2>/dev/null
launchctl bootstrap system /System/Library/LaunchDaemons/com.apple.smbd.plist 2>/dev/null \
  || launchctl load -w /System/Library/LaunchDaemons/com.apple.smbd.plist 2>/dev/null
launchctl kickstart -k system/com.apple.smbd 2>/dev/null

echo "== 5) 防火墙放行 smbd =="
FW=/usr/libexec/ApplicationFirewall/socketfilterfw
"$FW" --getglobalstate 2>/dev/null
"$FW" --add /usr/sbin/smbd 2>/dev/null >/dev/null
"$FW" --unblockapp /usr/sbin/smbd 2>/dev/null >/dev/null
echo "  ok"

echo "== 6) 验证 =="
sleep 3
if lsof -nP -iTCP:445 -sTCP:LISTEN 2>/dev/null | head -3 | grep -q 445; then
  echo "  ✅ 445 已监听"
  lsof -nP -iTCP:445 -sTCP:LISTEN | head -3
else
  echo "  ⚠️  445 未监听。请手动：系统设置 → 通用 → 共享 → 打开「文件共享」（再跑本脚本第 3/4 步）"
fi
