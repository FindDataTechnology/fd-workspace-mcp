# 统一模型接入（MODEL.md）

多机协同的最大陷阱：**每台机器的 AI harness 都指向只在本机可达的模型端点**（`127.0.0.1:端口` / 局域网 `192.168.x`），所以"同一 base url + key"根本用不了，每加一台机器就得重新找 key、改配置。

## 系统方案：宿主经 mesh 暴露一个统一模型网关

```
   Mac（唯一能连上游模型的地方）
     cc-switch 监听 127.0.0.1:15721  （Anthropic 协议）
            ▲
     fd-workspace-gateway 监听 100.64.0.2:15723  ← mesh IP，所有机器可达
            ▲
    ┌───────┴────────┬──────────────┐
  Mac 本机         cheap9          windows
  ANTHROPIC_BASE_URL = http://100.64.0.2:15723  （三台同一份）
```

**所有机器用同一份配置**：
```bash
export ANTHROPIC_BASE_URL="http://100.64.0.2:15723"
export ANTHROPIC_AUTH_TOKEN="PROXY_MANAGED"     # 网关再向上游鉴权
export ANTHROPIC_MODEL="claude-haiku-5-5"
```
协议无关转发：`/v1/messages`（Anthropic）、`/v1/chat/completions`（OpenAI 兼容）都按原样透传；上游返回的真实状态码也透传。

## 起网关（在宿主 Mac 上，常驻）

```bash
# 手动
fd-workspace-gateway --listen 100.64.0.2:15723 --upstream http://127.0.0.1:15721
# 常驻：launchd cloud.finddata.fd-gateway（RunAtLoad+KeepAlive，已装）
launchctl list | grep fd-gateway
```

## 各机器接入

| 机器 | 模型接入 |
|---|---|
| Mac | 直接用本地 15721，或也用 100.64.0.2:15723（一致） |
| cheap9 | `/etc/profile.d/fd-model.sh` 已写；`bash -lc` 生效；`claude -p "..."` 实测通 |
| windows | 用户环境变量已设（`[Environment]::SetEnvironmentVariable ... "User"`）；curl 调网关通，claude 交互式可用 |

## 实测结论（2026-11-30）

- cheap9 装 `@anthropic-ai/claude-code` 2.1.332，配 gateway 后 `claude -p` 真返回模型输出（`CHEAP9-OK`/`PERSIST-OK`）。
- windows 经 `curl http://100.64.0.2:15723/v1/messages` 拿到真回复；但 windows 上 `claude -p` 在无交互 SSH 会话里会卡（stdin/PTY 问题，**非模型链路问题**）——交互式桌面会话正常。
- 三台同一 base url，就是"同一份 base url + key"的落地。

## 约束与坑

- **上游（cc-switch 15721）是 Anthropic 协议专用**：直接打 `/v1/chat/completions` 会报"未配置供应商"；OpenAI 兼容的 harness 要走别的上游或网关转换。
- **gateway 依赖 Mac 在线 + cc-switch 在跑**：Mac 休眠则全网掉模型。要稳定就把 Mac 当常开宿主，或把 cc-switch 换成可常驻的服务。
- 端口 15723 是 mesh 暴露口；别与 NodePort 范围（Mac 无此约束）或其他本地端口冲突。