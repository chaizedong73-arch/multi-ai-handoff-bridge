# 多AI交接桥 (Multi-AI Handoff Bridge)

<p align="left">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

<p align="left">
  <img src="https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square" alt="MIT License" />
  <img src="https://img.shields.io/badge/MCP-stdio-0ea5e9?style=flat-square" alt="MCP stdio" />
  <img src="https://img.shields.io/badge/LLM_%E8%B0%83%E7%94%A8-0_(%E5%85%A8%E6%9C%AC%E5%9C%B0)-10b981?style=flat-square" alt="零 LLM 调用" />
  <img src="https://img.shields.io/badge/%E5%B3%B0%E5%80%BC%E5%86%85%E5%AD%98-~0.5_GB-6366f1?style=flat-square" alt="峰值内存约 0.5 GB" />
  <img src="https://img.shields.io/badge/%E6%B5%8B%E8%AF%95-41%2F41-10b981?style=flat-square" alt="41/41 测试通过" />
</p>

> 把 A agent 干过的事，送到 B agent 手里——**跨产品、全本地、零额度、不上传任何数据**。

你同时用 ChatGPT、Codex、Claude、Trae 等多个 AI，它们的会话格式互相隔离，换手时新 AI 不知道旧 AI 干过什么。本桥自动读取各 agent 留在本机的公开会话记录，建一个可检索的证据库；接手方通过 MCP 工具 `get_handoff_brief` 按需生成一份《交接简报》——**每条都带原始日志行号，可回查核对**。

**按需冷启动、跑完即退，无常驻服务；全链路不调用任何 LLM、不联网上传，隐私数据不出本机。**

<p align="center">
  <img src="assets/architecture-handoff.svg" alt="Multi-AI Handoff Bridge 四环节全本地架构图" width="100%" />
</p>

---

## 产品化状态（项目 C，2026-12-11）

已在真实本机环境做过端到端审计，不是只跑合成样例：

- **41/41 测试通过**（`test_v076.py` 19 项 + `test_security.py` 22 项）。
- **真实本机索引**：3,963 个可检索块、8 类来源标签；内置采集器发现 **147 个会话**（近 14 天活跃 79 个）。
- **真实 MCP 调用**：`initialize` → `tools/list` → `tools/call` 成功；在 3,963 块索引上冷启动 `get_handoff_brief` 耗时 **19,700 ms**、返回 27,743 bytes（单次样本，不是 P95）。
- **诚实缺口**：目前只有 1 个 MCP 工具；多步编排、重排、引用校验、指标与一键安装尚未产品化。

里程碑与验收标准见 **[PRODUCT.md](PRODUCT.md)**；可复算的审计证据见 **[docs/audit-2026-12-11.md](docs/audit-2026-12-11.md)**。

> **基准说明**：下方 `95.9/100` 是 2026-12-04 的**历史合成样例**结果。`eval_brief.py` 需要配套合成事件语料，而仓库不包含该语料，因此本次审计**没有重跑**，也**不把它当作当前产品指标**。

---

## 它是什么 / 不是什么（诚实边界）

| 能做（实测） | 不能做 |
|---|---|
| 跨产品采集会话与文件操作证据（redact 掩码） | 不做实时共享记忆（agents 不写共享存储） |
| 增量懒补（行偏移水位线，无新行不耗资源） | 不做任务派发/消息（等 A2A 生态，见 Roadmap） |
| 三路混合检索（向量+关键词+结构化过滤） | 简报无 LLM 综合——**是线索+出处，不是终稿** |
| 交接简报：意图/成果/决策/未完成线头/路径/时间线/Git 证据 | 长线项目历史召回有上限（实测 78.9/100，见验收） |
| 行号回查（控制台/API 可逐条核对原始事件） | 封闭产品（如 ChatGPT 桌面版）需配套事件监控器采集 |

**实测 / 历史基准说明**：
- **当前测试状态（2026-12-11）**：**41/41** 全绿（`19` 项管道契约 + `22` 项安全契约）。
- **历史回归评测（3 个合成用例）**：均分 **95.9 / 100**（`100.0 / 94.3 / 93.3`，2026-12-04）。见上方基准说明，本次审计未重跑。
- **归属隔离（历史）**：四端成果归属 **100%**、外部误召 **0%**。
- **真实交接场景验收（历史）**：短中程活跃项目 `100/100`、长线历史项目 `78.9/100`（答案 key 机械打分、行号扎根原始日志）。
- **资源开销**：全程内存 `~0.5 GB` 峰值（默认 `light` numpy 后端约 `470 MB`、零 PyTorch）；历史简报耗时 5–8 秒，当前在 3,963 块本机索引上的冷启动 MCP 调用为 **19.7 s**（N=1）。

---

## 架构（四个环节，全部可检查）

```text
① 采集   ingest/export-corpus.mjs 只读导出各 agent 公开会话（redact 掩码）
            └─ 可选：外部事件监控器的 events.jsonl（增量懒补）
② 归一化  events_to_corpus.py → 语料 JSONL（水位线幂等）
③ 检索   store_light.py：docs.jsonl + emb.npy + numpy 融合（零 torch）
            └─ 嵌入：ONNX（默认 int8，可选 fp32 与 ST 语义逐位一致）
④ 简报   handoff_brief.py → 《交接简报》（每条带 events.jsonl:行号，可选附 Git/维护日志证据）
```

存储后端默认 `light`（纯 numpy，~470MB）；保留 `MULTI_AI_STORE=seekdb` 旧路径作对照。

---

## 快速开始

前提：Windows + WSL2（Ubuntu 等含 `python3`、`node`）。

```bash
# WSL 内，仓库根目录
bash install.sh                                  # venv + 依赖 + 嵌入模型(int8) + 自检

# 采集你本机的 agent 会话（内置：DeepSeek Harness / WorkBuddy / Codex CLI）
node ingest/export-corpus.mjs --out ingest/out/corpus.jsonl

# 导入检索库（首次全量；此后可用 catchup 增量）
"$HOME/handoff-bridge-venv/bin/python" backend/importer.py

# 试一份简报
"$HOME/handoff-bridge-venv/bin/python" backend/handoff_brief.py \
  --intent "B 接手 A 的某项目" --topic "项目名 关键词" --src agentA --dst agentB \
  --out /tmp/brief.md
```

人工检查界面（可选）：Windows 侧双击 `start-bridge.cmd` → `http://localhost:8765`，四个环节逐项可查、简报引用可逐条回查原始事件。`stop-bridge.cmd` 停止。

### 让 AI 直接调用（推荐）

注册 MCP 工具 `get_handoff_brief`（参数：`src`=交出方、`dst`=接手方、`topic`=主题关键词、`intent`=接手意图、可选 `repo_dirs`），AI 在接手场景自动调用，无需常驻服务：

<details>
<summary>ZCode（<code>~/.zcode/cli/config.json</code> → mcp.servers）</summary>

```json
"handoff-bridge": {
  "command": "node",
  "args": ["<仓库路径>/mcp/handoff-bridge-mcp.mjs"],
  "env": { "HB_AGENT": "zcode", "HB_TIMEOUT_MS": "300000" }
}
```
</details>

<details>
<summary>Codex CLI（<code>~/.codex/config.toml</code>）</summary>

```toml
[mcp_servers.handoff-bridge]
command = "node"
args = ["<仓库路径>/mcp/handoff-bridge-mcp.mjs"]
env = { HB_AGENT = "codex", HB_TIMEOUT_MS = "300000" }
```
</details>

<details>
<summary>Trae / 其他 MCP 客户端（stdio MCP 通用格式）</summary>

```json
{ "command": "node", "args": ["<仓库路径>/mcp/handoff-bridge-mcp.mjs"],
  "env": { "HB_AGENT": "trae", "HB_TIMEOUT_MS": "300000" } }
```
</details>

环境变量：
- `HB_CATCHUP=0`：关闭简报前增量补录（只读评测与生产库审计推荐）；
- `MULTI_AI_EVENTS`：指向外部事件流（可选）；
- `HB_REPO_DIRS` / `--repo-dir`：按需补充只读 Git 提交与维护日志证据（`HB_REPO_EVIDENCE=0` 禁用）；
- `HB_REGISTRY`：指向进程登记中心（可选，未配置则跳过登记）。

---

## 隐私立场

- 全部计算与数据留在本机；简报管道**不调用任何 LLM、不联网**（嵌入模型本地 ONNX 推理）。
- 采集器只读导出 agent 的**公开**会话与文件操作，带 redact 掩码；密钥类内容不入库。
- `events.jsonl`、语料、向量库全部落本机数据目录；本仓库不含任何用户数据。

## 采集器适配现状

内置：**DeepSeek Harness / WorkBuddy / Codex CLI** 三类本地 agent 会话。其他产品（Claude Code、ChatGPT 桌面版等）需要为它们的私有会话格式写适配器——欢迎 PR；`ingest/lib/session-index.mjs` 是适配器基座。

## 版本与验收进展

- **v0.7.6**（2026-12-04）：
  - **归属隔离与可回溯历史窗口**：交接主体段仅展示交接双方（交出方成果独立标注、配额优先，外部 agent 留外部参考段）；历史项目自动按最新匹配活动锚定末段 14 天窗口；支持只读补召原始事件流（上限 64 MiB / 200,000 行）并拒绝未来时间戳事件。
  - **只读 Git / 维护日志补充证据（第 ⑩ 节）**：支持 `--repo-dir`、`HB_REPO_DIRS`、MCP `repo_dirs` 按 topic 关键词补充最多 3 仓证据（单仓最多 8 条提交与 8 条日志，总计最多 24 条）。
  - **进程组超时清理加固**：启动器运行于 `setsid --wait` 独立进程组并原子发布 PGID，超时触发 cancel 标记后执行 `TERM/KILL` 确认退出，零临时文件残留。
  - **验收**：18 项单测全绿，原 3 例均分由 94.6 提升至 **95.9 / 100**，四端成果归属 100%、外部误召 0%。
- **v0.7.2**（2026-11-12）：内存优化（light 后端，简报全链 1458MB→472MB）；实时性硬验收；MCP 接入 ZCode；本仓库首次公开发布。

```bash
# 本地单测与评测（WSL 环境）
cd backend
python -m unittest test_v076.py -v
python -m unittest test_security.py -v
python run_eval_suite.py   # 历史合成样例评测；需配套合成事件语料
```

## Roadmap

- **本地小模型简报**：用本地 LLM（如 Qwen 4B 级）做简报综合，解决无 LLM 管道的条目级筛选上限（红线不破：仍本地、零额度）。
- **多产品采集器**：逐步内置更多 agent 的会话适配器。
- **A2A 接入**：协议生态成熟后，桥的证据层直接作为 agent 互任务的事实来源。

---

## 同系列全本地 AI 工具

| 项目 | 解决什么问题 |
|---|---|
| **[dsh-reading-comfort](https://github.com/chaizedong73-arch/dsh-reading-comfort)** | 像素级逆向 WorkBuddy 配色，纯 CSS 拯救 DeepSeek Harness 浅色主题塌陷（[在线交互演示](https://chaizedong73-arch.github.io/dsh-reading-comfort/)） |
| **[agent-subtitle-workflow](https://github.com/chaizedong73-arch/agent-subtitle-workflow)** | 零基础音视频字幕提取 AI Agent 工作流：已有字幕优先、Whisper 可选、费用透明 |
| **[audio-memory](https://github.com/chaizedong73-arch/audio-memory)** | 本地录音记忆、转写、PPT OCR 与只读 MCP 个人资料网关 |

## License

[MIT](LICENSE)
