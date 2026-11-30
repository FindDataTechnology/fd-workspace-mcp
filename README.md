# fd-workspace-mcp

> **平台定位**：本仓是 `paas/openspec/changes/shared-agent-workspace` 能力（谦面/萬星共用的多 agent 共享工作区底座）的**参考实现**。产品化路径：抽成可部署 HTTP 服务，由 agent-runner / fleet-orchestration 按借用契约消费；本 CLI 保留供 BYO（自带机）场景。


Collaborative dev workspace primitives: a **shared fact tree** on one authoritative disk plus **POSIX-atomic claim/lease** so multiple devices, agents, and sessions can work on one project without stepping on each other.

Stdlib-only core. CLI + optional MCP surface. See `openspec/changes/collab-dev-workspace/` for the spec this implements.

## Why

Storing a claim in a shared DB is heavy; syncing copies across devices loses updates. The reliable primitive is a **local filesystem `mkdir`** on one authoritative host: whoever's `mkdir` wins, period. The claim always executes on the host (locally, or via `ssh <host> fd-workspace ...`), so it stays correct even when participants are remote and network-FS locks can't be trusted.

## CLI

```bash
fd-workspace --root /srv/workspace --owner me claim feature-x   # exit 0 acquired / 1 denied
fd-workspace --root /srv/workspace --owner me renew feature-x    # heartbeat
fd-workspace --root /srv/workspace --owner me release feature-x
fd-workspace --root /srv/workspace status feature-x              # running | stalled | dead | released
fd-workspace --root /srv/workspace sweep                        # reclaim expired
fd-workspace --root /srv/workspace list
fd-workspace --root /srv/workspace snapshot /backups/ws.tar.gz  # exclude .claims (no stale leases)
fd-workspace --root /srv/workspace restore  /backups/ws.tar.gz  # rebuild on a fresh host
```

Snapshot excludes `.claims/` so a restored host never resurrects stale leases (spec: "恢复后认领不残留"). The tar is a plain archive — upload it to S3/RustFS with your own tooling (git remote is the second recovery path).

Defaults come from `FD_WORKSPACE_ROOT` / `FD_WORKSPACE_OWNER`. The same logic runs over `ssh`, so a remote agent claims on the host's own disk.

## Lease model

- Claim = atomic `mkdir <root>/.claims/<unit>/`; heartbeat = a `touch`ed file; TTL lets a dead holder be taken over.
- Tunables (`FD_WORKSPACE_HEARTBEAT` 30s, `FD_WORKSPACE_LEASE_TTL` 300s, `FD_WORKSPACE_STALL_AFTER` 120s); TTL must exceed heartbeat.
- States: `running` / `stalled` (no renew, still leased) / `dead` (expired, takeable) / `released`.

## MCP

`pip install 'fd-workspace-mcp[mcp]'` then `fd-workspace-mcp` (env: `FD_WORKSPACE_ROOT`, `FD_WORKSPACE_OWNER`). Tools: `claim`, `renew`, `release`, `status`, `sweep`, `snapshot`, `restore`. Without the SDK, use the CLI.

## Test

```bash
python3 tests/test_claims.py   # 6 self-checks, no pytest needed
```
