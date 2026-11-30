---
name: collab-dev-workspace
description: Let multiple machines, each running their own AI harness, iterate on one shared project without stepping on each other. Sets up a shared workspace disk with claim/lease protection and a shared model gateway. Use when the user wants multi-agent / multi-machine / multi-session coding on one repo, "several agents on the same project", "stop agents clobbering each other", or to run a small team of AI agents against one codebase.
---

# collab-dev-workspace — 多机多 agent 协同迭代一个项目

**一句话**：一份共享项目盘 + 一把宿主本地原子锁（claim）+ 一个经网络可达的共享模型网关。任何机器跑自己的 harness，改同一份文件，互不踩踏。

判据（装完必须成立）：两台机器各 `claim` 同一单元 → 一个成功一个 `denied`；两台都能对这个盘上的文件做真实读写。

## 0. 安装

```bash
pipx install fd-workspace-mcp        # 或 pip install
fd-workspace --help
```

## 1. 选一台"宿主"并在它上面 init

宿主 = 一台**常开、其他机器能 ssh 到、且能连到模型**的机器（通常是你的主力机或一台服务器）。

```bash
# 在宿主上：
fd-workspace init --root /path/to/project --host <宿主的可达IP> \
  --upstream http://127.0.0.1:<本地模型端口>
```
它建好 `facts/` + `.claims/`，写 `~/.fd-workspace/config.json`，并打印**每台对等机该 export 的模型环境变量**（Anthropic 与 OpenAI 两个协议口）。

## 2. 在宿主上起模型网关（如果对等机连不到你的模型端点）

```bash
# Anthropic 协议（claude 等）
fd-workspace-gateway            # 读 config：监 <host>:claim_port -> anthropic_upstream
# OpenAI 兼容（qwen 等）
fd-workspace-gateway --openai   # 监 <host>:openai_port -> openai_upstream
```
建议做成常驻（launchd / systemd / supervisor）。

## 3. 每台对等机 join

```bash
fd-workspace join --host <宿主的可达IP> --root <本地工作副本路径>
```
打印该机要 `export` 的模型环境变量。对等机**不需要**共享盘或模型上游。

## 4. 认领与协作（核心纪律）

```bash
# 改任何东西之前先认领——claim 必须在【宿主本地】执行才原子
ssh <host> 'fd-workspace --root <盘> --owner <harness@机器> claim <unit>'   # 0=拿到 1=被占
ssh <host> 'fd-workspace --root <盘> --owner <harness@机器> renew <unit>'   # 长任务心跳
ssh <host> 'fd-workspace --root <盘> --owner <harness@机器> release <unit>'
ssh <host> 'fd-workspace --root <盘> list'                                   # 谁在干嘛
```
- `<unit>` = 一个有边界的功能单元（不是整文件）；不同单元可并行改同一文件的不同函数。
- `--owner` 必须写 `<harness>@<machine>`，和真实执行者一致。
- 编辑可走 sshfs 挂载（Linux/macOS）或 ssh 远程执行（Windows）；**认领永远 ssh 到宿主本地跑**。

## 5. 派活前自检

```bash
fd-workspace agents     # 本机哪些 harness 真能跑（不是"在 PATH"就算）
fd-workspace doctor     # 盘健康 / 活跃认领 / 过期
```

## 平台差异（实测）

| 平台 | 编辑共享盘 | 注意 |
|---|---|---|
| macOS/Linux | sshfs 挂载 `/mnt/<x>` | 认领仍 ssh 到宿主 |
| Windows | **不要挂载**：ssh 远程执行 | headless 下 claude 卡 PTY；用 qwen（`--auth-type openai`，配 OpenAI 网关口） |
| 任意 | 若宿主的模型端口只本机可达 | 用 `fd-workspace-gateway` 暴露到宿主的网络，对等机用同一 base url |

## 更多
- `MULTI-AGENT.md` — 多 agent 并发迭代的实操与坑
- `MODEL.md` — 共享模型网关的设计与协议
- 仓库：https://github.com/FindDataTechnology/fd-workspace-mcp
