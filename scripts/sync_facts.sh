#!/bin/sh
# Sync the facts tree with the cheap-4 workspace host.
#   scripts/sync_facts.sh pull [local_facts_dir]
#   scripts/sync_facts.sh push [local_facts_dir]
#
# The host is authoritative for shared facts; each device keeps a local working
# copy. Facts are append-oriented (one fact = one uniquely-named file), so both
# directions run WITHOUT --delete: a device never wipes another's additions.
# Deletions/renames are done deliberately, not by sync.
set -eu
HOST="${FD_WORKSPACE_HOST:-root@100.64.0.12}"
REMOTE="${FD_WORKSPACE_REMOTE:-/srv/fd-workspace/facts/}"
LOCAL="${2:-$(cd "$(dirname "$0")/../.." && pwd)/facts}"
SSH="ssh -o BatchMode=yes"

case "${1:-}" in
  pull) rsync -az -e "$SSH" "$HOST:$REMOTE" "$LOCAL/" ;;
  push) rsync -az -e "$SSH" "$LOCAL/" "$HOST:$REMOTE" ;;
  *) echo "usage: $0 pull|push [local_facts_dir]" >&2; exit 2 ;;
esac
echo "facts synced ($1) with $HOST:$REMOTE"
