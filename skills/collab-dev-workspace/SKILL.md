---
name: collab-dev-workspace
description: Join a shared collaborative dev workspace so multiple devices, agents, and sessions work on one project without stepping on each other. Installs fd-workspace (POSIX-atomic claim/lease + shared fact tree) and wires it into your AI harness. Use when the user wants multi-agent / multi-session / multi-device coding on one repo, asks to "set up a shared workspace", "claim before editing", "stop agents clobbering each other", or wants a team of agents iterating on one project.
---

# collab-dev-workspace — 多设备/多 agent/多 session 协作开发

一条可靠原理：**一个权威盘 + 一把本地文件系统锁**。改东西前先 `claim`（宿主本地原子 `mkdir`），收工 `release`；死掉的会话靠租约 TTL 自动可夺，永不锁死。事实（决策/约定/教训）放同一个盘的 `facts/` 树，用 `rg` 召回。

> 注意：市面 pack 只能引用 registry 在册的托管 MCP，**碰不到你本机的盘**。所以 BYO 本机场景用本 skill 做本地安装，不是市场 pack。

## 1. 安装工具（stdlib-only，无依赖）

```bash
pipx install fd-workspace-mcp          # 或：pip install fd-workspace-mcp
# 未发布时从源码：
# git clone https://github.com/FindDataTechnology/fd-workspace-mcp && pipx install ./fd-workspace-mcp
fd-workspace --help
```

## 2. 选定工作区根（权威盘）

工作区根 = 一个所有参与者都能访问的目录（本机的一段路径，或挂载/ssh 到的宿主路径）。

```bash
export FD_WORKSPACE_ROOT=/path/to/project     # 权威盘
export FD_WORKSPACE_OWNER=me@this-device       # 认领身份（每设备/每会话唯一即可）
mkdir -p "$FD_WORKSPACE_ROOT/facts"            # 事实树，rg 召回
```

## 3. 接到你的 harness（MCP）

把 `fd-workspace` 登记为该 harness 的 MCP server（env 带上 root/owner）。各家写法：

```bash
# Claude Code
claude mcp add fd-workspace \
  --env FD_WORKSPACE_ROOT="$FD_WORKSPACE_ROOT" --env FD_WORKSPACE_OWNER="$FD_WORKSPACE_OWNER" \
  -- fd-workspace-mcp
# 或写进项目 .mcp.json 的 mcpServers（command: fd-workspace-mcp, env: {...}）

# 其它 harness：在它的 MCP 配置里加一个 stdio server，command=`fd-workspace-mcp`，env 同上。
```

工具：`claim` / `renew` / `release` / `status` / `sweep`。没有 MCP 面也能直接用 CLI。

## 4. 远端参与者（在别的机器上）

工具和锁都在**宿主本地**执行，所以你不需要可靠的网络文件系统锁：

```bash
ssh <host-user>@<host> 'cd <workdir> && FD_WORKSPACE_OWNER=me@remote fd-workspace claim <unit>'
```

编辑可走挂载，但**认领永远 ssh 到宿主本地跑**——这就是它可靠的原因。

## 4b. 派活前：harness 健康自检

```bash
fd-workspace agents     # 列本机真正能跑的 harness（不是"在 PATH 上"就算）
```
存在不等于可跑（如 codex 二进制坏报 ENOENT）。派给某台机器前先跑这个，跳过坏的。多 agent 协同的完整手册见 `MULTI-AGENT.md`。

## 5. 纪律（agents 照做）

- 动某个 change / worktree / 文件集前：`fd-workspace claim <unit>`（exit 0 才继续，1 = 被人占）。
- 长任务期间：每隔 ~30s `fd-workspace renew <unit>`（或让宿主定期跑 `sweep`）。
- 收工：`fd-workspace release <unit>`。
- 事实写进 `facts/`（一条 markdown，文件名即 slug），召回用 `rg facts/`。
- 看谁在干嘛：`fd-workspace list`（running / stalled / dead / released）。

## 验收（判据）

两个会话对同一 unit 各 `claim` 一次 → 一个 exit 0、一个 exit 1；`release` 后另一方 `claim` 成功；持有者停心跳超过 `FD_WORKSPACE_LEASE_TTL` 后另一方可夺取。做到这三条即协作面成立。
