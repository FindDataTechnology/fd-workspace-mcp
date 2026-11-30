#!/bin/sh
# facts 树现在就在本机 Mac（/Users/chengsishi/finddata/facts），无需远端同步。
# 保留此脚本仅作说明：collab-dev-workspace 的文件宿主已回到 Mac 本地。
echo "facts 树在本机：$(cd "$(dirname "$0")/../.." && pwd)/facts   （无需同步）"
