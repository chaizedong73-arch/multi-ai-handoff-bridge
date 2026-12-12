# 多AI交接桥 (Multi-AI Handoff Bridge)

<p align="left">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

<p align="left">
  <img src="https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square" alt="MIT License" />
  <img src="https://img.shields.io/badge/MCP-stdio-0ea5e9?style=flat-square" alt="MCP stdio" />
  <img src="https://img.shields.io/badge/LLM_%E8%B0%83%E7%94%A8-0_(%E5%85%A8%E6%9C%AC%E5%9C%B0)-10b981?style=flat-square" alt="零 LLM 调用" />
  <img src="https://img.shields.io/badge/%E5%B3%B0%E5%80%BC%E5%86%85%E5%AD%98-~0.5_GB-6366f1?style=flat-square" alt="峰值内存约 0.5 GB" />
  <img src="https://img.shields.io/badge/%E6%B5%8B%E8%AF%95-49%2F49-10b981?style=flat-square" alt="49/49 测试通过" />
  <a href="https://github.com/chaizedong73-arch/multi-ai-handoff-bridge/actions/workflows/portable-eval.yml"><img src="https://github.com/chaizedong73-arch/multi-ai-handoff-bridge/actions/workflows/portable-eval.yml/badge.svg" alt="Portable Eval CI" /></a>
</p>

> 把 A agent 干过的事，送到 B agent 手里——**跨产品、全本地、零额度、不上传任何数据**。

你同时用 ChatGPT、Codex、Claude、Trae 等多个 AI，它们的会话格式互相隔离，换手时新 AI 不知道旧 AI 干过什么。本桥自动读取各 agent 留在本机的公开会话记录，建一个可检索的证据库；接手方通过 MCP 工具 `get_handoff_brief` 按需生成一份《交接简报》——**每条都带原始日志行号，可回查核对**。

**按需冷启动、跑完即退，无常驻服务；全链路不调用任何 LLM、不联网上传，隐私数据不出本机。**

<p align="center">
  <img src="assets/architecture-handoff.svg" alt="Multi-AI Handoff Bridge 四环节全本地架构图" width="100%" />
</p>

---

## 可靠性与评测工程交付（`v1.1`，2026-12-12）

在两套真实本机负载上完成端到端实测——(A) 跨 Agent 生产语料（`3,963` 索引块 / `58,559` 行原始 `events.jsonl` + 真实 Git + MCP stdio）与 (B) `career` 82 条实采 JD 流水线 Dogfood（`246` ONNX 索引块，严格只读）——并已接入 **GitHub Actions CI**（`push`/`PR` 自动运行 `eval/reproduce.sh --mode portable`，`ubuntu-latest` 实跑 **29 s** / 复现 **10.8 s** 全绿）与**全空 `HOME` 干净克隆验证**（**22.4 s**，exit 0）：

- **单测与契约**：**49/49 全绿**（`test_v076.py` 19 + `test_security.py` 22 + `eval/test_eval_harness.py` 5 + `eval/test_spike_10x3.py` 3），已验证兼容 Windows 挂载盘、原生 WSL 干净克隆与 GitHub Actions `ubuntu-latest`。
- **50 任务可靠性基准（`eval/benchmark_v1.json` v1.2.0；Before 44 任务 `24392c6` → 加固后 50 任务 `v1.1`）**：
  - **任务成功率**：**`77.3%`（`34/44`）→ `96.0%`（`48/50`）**；轨迹序列合规率 **`100.0%`（`50/50`）**。
  - **引用准确率（Live）**：**`99.5%`（`1,513/1,521`）→ `100.0%`（`1,855/1,855`，0 悬空 / 0 错配）**。
  - **Dispatch 失败恢复率**：**`35.7%`（`5/14`）→ `71.4%`（`10/14`，2.0×）**（诚实保留 2 例 `F13_RECOVERY_FAILED`：`T23`、`T24`）。
  - **热态延迟（`concurrency=1`，`N=42`）**：P50 **`1,294.7 ms`**，P95 **`1,774.4 ms`**（冷启动 `[2,872.9, 4,320.0, 4,452.0] ms`）。
  - 完整 50 任务报告：**[docs/eval-v1.1-50tasks.md](docs/eval-v1.1-50tasks.md)**。
- **14 类故障注入恢复率表（`F1`–`F14`，分母 = `42` 次注入失败）**：
  - **主动恢复率**：**`78.6%`（`33/42`）** · **安全受控率（恢复 + Fail-Closed）**：**`90.5%`（`38/42`）** · **未捕获崩溃**：**`0/42`（`0.0%`）** · **P50/P95**：`1,118.9 / 2,160.2 ms`。
  - **诚实保留 4 项真实短板**：`R30`（`F10` 越界整数行号）、`R31`（`F11` 伪造正文错配）、`R34`（`F12` 剥离半数出处字段）、`R39`（`F13` 语料未覆盖复合词）。
  - 完整表与一页失败分布图：**[docs/recovery-14class-v0.8.0.md](docs/recovery-14class-v0.8.0.md)** · **[docs/failure-distribution-v0.8.0.svg](docs/failure-distribution-v0.8.0.svg)**。
- **50 任务成本-质量曲线（50 个真实交接任务 × 4 路径 = 200 次执行，本机真实 `tokenizer.json`，统一严格评审 + 原子保对缓存压缩）**：
  - `single_heavy`：**`84.0%`（`42/50`）**，质量分 **`95.3`**，均值 **`10,670` tok/任务**，P50/P95 `1,406.8 / 1,841.3 ms`，Live 引用 `100.0%`
  - `small_first_routing`：**`84.0%`（`42/50`）**，质量分 **`94.6`**，均值 **`5,630` tok/任务（省 `47.2%`）**，P50/P95 `1,125.1 / 1,797.6 ms`，升级率 `54%`，Live 引用 `100.0%`
  - `cached_routing`：**`84.0%`（`42/50`）**，质量分 **`94.5`**，均值 **`4,068` tok/任务（省 `61.9%`）**，P50/P95 **`43.8 / 1,553.5 ms`**（P50 **提速 32.1×**），Brief/Embed 缓存命中 `48% / 34%`，Live 引用 `100.0%`
  - `small_only`（纯轻参照）：`62.0%`（`31/50`），质量分 `90.5`，`1,906` tok/任务（省 `82.1%`），P50/P95 `49.9 / 275.9 ms`
  - 50 任务报告与曲线图：**[docs/tokens-vs-success-v1.1-50tasks.md](docs/tokens-vs-success-v1.1-50tasks.md)** · **[docs/tokens-vs-success-scatter-v1.1-50tasks.svg](docs/tokens-vs-success-scatter-v1.1-50tasks.svg)** *（v0.8.0 30 任务历史版保留于 `docs/tokens-vs-success-v0.8.0.md`）*。
- **3 轮 × 20 任务等价隔离稳定性与方差（`career` 82-JD Dogfood，3 个独立 OS 子进程 + 重建临时 ONNX 索引 + 冷缓存 + 跨轮随机顺序 = 240 次实跑）**：
  - `cached_routing`：成功率 **`100.00% ± 0.00%`（`s²=0.0000`）**，Tokens **`1,855.1 ± 0.00`（`s²=0.0000`，省 `49.1%`）**，P95 **`29.0 ± 1.76 ms`（`s²=3.10`，CV `6.07%`）**，跨轮翻转 **`0/20`**
  - `single_heavy`：成功率 `100.00%`（`s²=0`），Tokens `3,646.8`（`s²=0`），P95 `38.5 ± 1.95 ms`（`s²=3.81`，CV `5.07%`），翻转 `0/20`
  - `small_first_routing`：成功率 `100.00%`（`s²=0`），Tokens `1,858.5`（`s²=0`），P95 `39.9 ± 3.13 ms`（`s²=9.82`，CV `7.85%`），翻转 `0/20`
  - `small_only`：成功率 `95.00%`（`s²=0`，三轮确定性复现 `C19` `F7_EMPTY_RETRIEVAL`），Tokens `1,461.5`（`s²=0`），P95 `11.5 ± 1.77 ms`（`s²=3.13`），翻转 `0/20`
  - 完整稳定性与 Dogfood 报告：**[docs/stability-3x20-v1.1.md](docs/stability-3x20-v1.1.md)** · **[docs/career-dogfood-v1.0.md](docs/career-dogfood-v1.0.md)**。
- **性能三元组（硬件 / 并发 / 输入长度分布）**：
  - **硬件**：`AMD Ryzen 7 8745HS`（12 逻辑核）、`9.7 GB RAM`、纯 CPU ONNX `light` 后端（`ORT 1.32.0`, `intra=1, inter=1`）、`WSL2 Linux 6.18.58.1`、`Python 3.14.4`、`Node v24.15.0`。
  - **并发**：`concurrency = 1`（顺序单 worker；冷/热启动分开统计；3×20 每轮独立子进程隔离）。
  - **输入长度分布**：50 任务基准字符 `min=2 / P50=64.0 / P95=196.3 / max=44,801`；50 任务成本-质量字符 `min=22 / P50=52.0 / P95=74.8 / max=91`；14 类注入字符 `min=14 / P50=40.0 / P95=43,897 / max=1,048,640`；`career` 3×20 字符 `min=28 / P50=44.0 / P95=57.3 / max=63`（`82` JD / `246` 块）。

### 干净环境一键复现（环境 + 命令 + 数据 + 预期输出）

**环境要求**：Linux / WSL2，`Python >= 3.10`、`Node >= 18`（MCP 单测）、`git`，执行 `pip install -r requirements.txt`（零 GPU、零 API Key、零私有数据）。  
**公开数据**：仓库内置 **[eval/fixtures/portable_corpus/events.jsonl](eval/fixtures/portable_corpus/events.jsonl)**（40 条合成事件 + 14 会话 = 54 块）及本仓 Git 历史。  
**干净环境审计**：**[docs/cleanroom-repro-v1.0.md](docs/cleanroom-repro-v1.0.md)**（全新 `/tmp` 克隆 + 空 `HOME` 实测 **22.4 s**、exit 0；记录并修复了 `v0.8.0-eval` 在干净环境暴露的 3 类真实失败点）。

```bash
# 1) 克隆并安装 Python 依赖（若已有环境可跳过）
git clone --branch v1.1 https://github.com/chaizedong73-arch/multi-ai-handoff-bridge.git
cd multi-ai-handoff-bridge
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 2) 一键便携复现（Linux / WSL / GitHub Actions CI，零私有数据）
HB_VENV_PY="$PWD/.venv/bin/python" bash eval/reproduce.sh --mode portable

# Windows PowerShell 封装入口（自动调用 WSL）
powershell -NoProfile -ExecutionPolicy Bypass -File eval/reproduce.ps1 -Mode portable

# 可选：本机 50 任务真实语料 / 3×20 等价隔离稳定性 / career 82-JD Dogfood
bash eval/reproduce.sh --mode local
python eval/eval_stability_3x20.py --jd-dir /path/to/career/jobs/jd-analysis --run-dir eval/runs/stability-repro --cooldown-sec 10
```

**预期输出（`--mode portable`，空 `HOME` 纯 `hash` 兜底，约 22 s）**：
```text
Ran 41 tests ... OK
Ran 8 tests ... OK
[import] {"written": 54, "skipped": 0, "byKind": {"message": 40, "change": 0, "session": 14}, "collectionCount": 54}
================ PORTABLE REPRO SUMMARY ================
Elapsed: ~22s | Embedding: hash | Tokenizer: regex_fallback
Spike Determinism : 30/30 (100.0%)
Spike Raw->Guarded: 90.0% (0 crashes) -> 80.0% (0 crashes)
3-Path single_heavy        : success=22/22 (100.0%), mean_tokens=1031 (+0.0% vs heavy)
3-Path small_first_routing : success=22/22 (100.0%), mean_tokens=671 (+35.0% vs heavy)
3-Path cached_routing      : success=22/22 (100.0%), mean_tokens=591 (+42.7% vs heavy)
3-Path small_only          : success=14/22 (63.6%),  mean_tokens=374 (+63.7% vs heavy)
========================================================
```
*（若已通过 `bash download-model.sh` 下载本地 ONNX 模型与 `tokenizer.json`，脚本自动切为 `Embedding: onnx | Tokenizer: tokenizer.json`，输出 `1724 / 1172 (-32.1%) / 1052 (-39.0%) / 712` tokens，成功率同为 `22/22` 与 `14/22`。）*

完整文档：**[一页公开 Benchmark 报告](docs/BENCHMARK_REPORT.md)** · **[版本发布说明 (CHANGELOG)](CHANGELOG.md)** · **[PRODUCT.md](PRODUCT.md)** · **[eval/FAILURE_TAXONOMY.md](eval/FAILURE_TAXONOMY.md)** · **[docs/cleanroom-repro-v1.0.md](docs/cleanroom-repro-v1.0.md)** · **[docs/stability-3x20-v1.1.md](docs/stability-3x20-v1.1.md)** · **[docs/eval-v1.1-50tasks.md](docs/eval-v1.1-50tasks.md)**。

> **基准说明**：下方 `95.9/100` 是 2026-12-04 的**历史合成样例**结果，不作为当前可靠性指标。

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
