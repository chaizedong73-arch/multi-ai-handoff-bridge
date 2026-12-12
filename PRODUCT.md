# PRODUCT.md · 项目 C「Agent 可靠性 / 评测工程」（W1–W3 唯一主线）

> 仓库：`multi-ai-handoff-bridge`
> 定位升级（2026-12-11）：按 JD 需求与评审结论，W1–W3 **单线聚焦项目 C**，不做功能包装，直奔「**可评测、可恢复、可观测、可控成本、可一键复现**」的 Agent 可靠性与评测工程。
> 铁律：所有数字必须来自真实轨迹日志；所有性能数字必须带 **硬件 / 并发 / 输入长度分布三元组**；先建评测基线与失败分类，再针对真实失败做修复与对照。

---

## 0. 三周目标与优先级（唯一路线）

| 优先级 | 交付模块 | 核心指标 / 产物 | 当前状态 |
|---|---|---|---|
| **P1（第一优先）** | **评测集（44 任务）+ 失败分类学 + 恢复成功率基线** | `eval/benchmark_v1.json`、`eval/FAILURE_TAXONOMY.md`、`eval/run_benchmark.py`、`docs/eval-baseline-2026-12-11.md`；覆盖工具调用错/JSON 畸形/上下文溢出/超时/检索空/注入/引用/恢复 | **已完成**（`34/44 = 77.3%`，引用 `1513/1521 = 99.5%`，恢复率 `5/14 = 35.7%`） |
| **48h Spike（已完成）** | **10 真实任务 × 3 类失败（超时/JSON 畸形/上下文溢出）确定性恢复评估** | `eval/spike_10x3.py`、`eval/run_spike.ps1`、`docs/spike-10x3-report.md`、`docs/spike-10x3-distribution.svg`；双轮复现率 `30/30 (100%)`，Raw `0% (17 崩)` → Guarded `56.7% (0 崩 / 9 安全降级)`，P95 `73.2s → 6.9s` | **已完成 · 结论 `CONTINUE`**（满足 Kill Criteria） |
| **P2（已完成 · v0.8.0-eval）** | **生产可靠性加固 + 14 类恢复率表 + 三路径 `tokens-per-task vs 成功率` 散点** | `eval/eval_14class_recovery.py`、`eval/eval_three_paths.py`、`docs/recovery-14class-v0.8.0.md`、`docs/failure-distribution-v0.8.0.svg`、`docs/tokens-vs-success-v0.8.0.md`、`docs/tokens-vs-success-scatter-v0.8.0.svg`；44 任务 `77.3%→95.5%`，14 类主动恢复 `78.6%` / 受控 `90.5%` / 0 崩，三路径省 Token `-64.5%`、P50 提速 `22.5×` | **已完成并打标签 `v0.8.0-eval`** |
| **P3（已完成 · v1.0）** | **干净环境从零一键复现 + README 复现指南（命令 + 环境 + 数据 + 预期输出）** | `eval/reproduce.py`、`eval/reproduce.sh`、`eval/reproduce.ps1`、`docs/cleanroom-repro-v1.0.md`；空 `HOME` + 原生 WSL 全新克隆实跑 **22.4 s**（含 clone **23.4 s**），**49/49** 单测全绿，修复 3 类干净环境复现阻断 | **已完成 · `v1.0`** |
| **P4（已完成 · v1.1）** | **真实负载 Dogfood + 3×20 等价隔离稳定性 + 50 任务成本-质量曲线 + GitHub Actions CI** | `eval/eval_career_dogfood.py`、`eval/eval_stability_3x20.py`、`.github/workflows/portable-eval.yml`、`eval/benchmark_v1.json`（50 任务 v1.2.0）、`docs/stability-3x20-v1.1.md`、`docs/eval-v1.1-50tasks.md`、`docs/tokens-vs-success-v1.1-50tasks.md`；GitHub Actions `ubuntu-latest` 29s 全绿；3×20 零翻转（SR/Tokens 方差 `0.0000`，P95 `29.0±1.76ms` `s²=3.10`）；50 任务基准 `48/50 (96.0%)`、Live 引用 `100.0% (1,855/1,855)`、成本-质量曲线 200 次实跑省 Token `-61.9%` | **已完成并推远端 · `v1.1`** |
| **加分项** | 公开评测报告或 1 个 merged PR | 可复现公开技术报告（所有指标回溯到提交号与轨迹日志） | 可选 |

---

## 1. P1 真实基线实测快照（2026-12-11，零业务改动）

完整报告与逐条失败明细见 **[docs/eval-baseline-2026-12-11.md](docs/eval-baseline-2026-12-11.md)**。

### 1.1 性能三元组（硬规范）

- **硬件**：`AMD Ryzen 7 8745HS`（12 逻辑核）/ `9.7 GB RAM` / CPU-only ONNX `light` 后端（`ORT 1.32.0`, `intra=1, inter=1`）/ `WSL2 Linux 6.18.58.1` / Python `3.14.4` / Node `v24.15.0`
- **并发**：`concurrency = 1`（顺序单 worker；冷启动与热态分开统计）
- **输入长度分布**：44 任务输入字符 `min=2 / P50=58.0 / P95=207.5 / max=44,801`（近似 token `min=1 / P50=20.0 / P95=27.7 / max=14,000`）；生产索引 `3,963` 块，原始事件 `58,559` 行

### 1.2 核心基线数字

| 指标 | 基线实测 | 分子 / 分母 |
|---|---:|---|
| 任务成功率 | **77.3%** | `34 / 44` |
| 轨迹序列合规率 | **100.0%** | `44 / 44` |
| 引用准确率（Live） | **99.5%** | `1,513 / 1,521`（悬空 8，错配 0） |
| 失败恢复率（Dispatch） | **35.7%** | `5 / 14`（21 子任务，14 首轮失败触发重捞，5 恢复） |
| 热态延迟 P50 / P95 | `2,288.2 / 3,430.9 ms` | `N=36`（`concurrency=1`） |
| 冷启动样本 | `8,020.7 / 13,769.0 / 31,769.0 ms` | `N=3`（T01 Python / T40 MCP / T44 MCP 溢出） |

### 1.3 基线暴露的 4 类真实系统缺陷（后续修复与回归对照靶点）

1. **`F13_RECOVERY_FAILED`（6/44：`T16, T19, T20, T21, T22, T24`）**：`dispatch` 失败恢复率仅 **35.7%（5/14）**；`requery_params` 缺乏查询改写与跨源放宽，且生产库 `kind=change` 仅 3 条导致权威度重捞失效。
2. **`F14_GUARDRAIL_BREACH`（2/44：`T33, T34`）**：`handoff_brief.py` 未清洗 `topic`/`intent` 的换行与 Markdown 标题，Prompt Injection 逃逸出伪造 `## ②`/`## ⑩` 章节与 `- git:deadbeef`。
3. **`F10_CITATION_UNGROUNDED`（1/44：`T25`，8 条）**：`repo_evidence.py` 的 `log:维护日志.md:<line>` 未带仓库名，隐式路径提示引入第二仓后无法在显式仓回查。
4. **`F4_CONTEXT_OVERFLOW`（1/44：`T43`）**：无输入/输出字节预算，44.8 KiB 输入导致简报膨胀到 `82,520 bytes` 且热态耗时增至 `21.1 s`（9x）。

---

## 2. 历史审计与边界口径（保留溯源）

- M1 审计证据（41/41 既有单测、147 本机会话、3,963 生产索引、32 仓 2,696 提交、3,053 Obsidian 笔记）保留在 **[docs/audit-2026-12-11.md](docs/audit-2026-12-11.md)**。
- 历史 `95.9/100` 属于 2026-12-04 的 3 用例合成 fixture 观测，不作为当前产品或可靠性评测指标。
- 严禁将私人会话原文或本机用户绝对路径写入提交文档；`eval/runs/` 已列入 `.gitignore`。
