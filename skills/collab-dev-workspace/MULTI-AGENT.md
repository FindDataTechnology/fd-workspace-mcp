# 多 agent 协同迭代 — 实操手册（2026-11-30 实测后更新）

一次真实的双 agent 并发迭代（两个 harness 同时改同一仓）暴露的问题与对策。**读完再派活。**

## 核心流程（必须按序）

```bash
# 1. 机器诊断：确认有真能跑的 harness（别假设有就可用）
fdws-agents            # 列本机可用的 harness（可选装）

# 2. 派活前先认领，认领身份 = 真实执行者
fd-workspace --root <ws> --owner claude@mac claim <unit>
#    ↑ owner 必须写「harness@机器」，不是随便的名字

# 3. agent 动手前，把认领 token/owner 作为 prompt 的一部分给它
# 4. agent 收工后立即 release
# 5. 另一 agent 想改同一单元前也必须 claim（会拿到 denied，别绕过）
```

## 实测踩到的坑（真实，不是推测）

| # | 症状 | 原因 | 对策 |
|---|---|---|---|
| 1 | agent 改了文件但认领 owner 写着别的名字 | 认领和工作脱节，agent 不知道自己是 owner | `--owner <harness>@<machine>`，prompt 里明确写 owner |
| 2 | windows 上 `command -v claude` 找不到 | harness 在 `%APPDATA%\npm`，SSH 会话 PATH 没有 | 用 `walias` 或 `PATH="$APPDATA/npm:$PATH"`；Git Bash 下 Windows 路径会被转坏，**走 PowerShell** |
| 3 | `codex` 报 `ENOENT .../codex-darwin-arm64/...` | 二进制损坏/缺失 | 派活前 `fdws-agents` 健康自检，跳过坏的换下一个 |
| 4 | 两个 agent 都想改 core.py | 单元粒度太粗（整文件） | 单元按**功能**切分（如 `ci-validate`/`ci-doctor-enhance`），不同单元可改同文件的不同函数 |
| 5 | 并发改完不知谁的改动还在 | 无合并校验 | 收工后跑 `python3 tests/...` + grep 各自特征，确认都存活 |

## 单元粒度建议

- 单元 = **一个有边界的功能改动**，不是"整个文件"或"整个模块"。
- 同一文件的不同函数被不同单元改是安全的——因为 claim 保护的是"谁在动这个单元"，而 git/测试保证最终一致。
- 真正冲突（同一函数）才需要串行。

## 派给远端 agent 的模板

```bash
# Mac 本地
fd-workspace --root ... claim ci-foo    # owner: claude@mac
claude -p "你在 <repo>，你持有认领单元 ci-foo。只做：<具体任务>。只改 <文件>。收工跑测试。"

# windows（经 fdmac，走 PowerShell 调 harness）
ssh windows 'MSYS_NO_PATHCONV=1 powershell -File ...'  # harness 在 %APPDATA%\npm

# cheap9：目前无 harness（只有 python3），只能当"认领守护/构建"，不能当 agent 跑
```
