# 项目 C · 48 小时 Spike 报告：10×3 确定性故障注入与恢复评估（2026-12-12 02:38:02）

- **基线提交**：`47e1793`（零业务代码改动，纯评测与恢复策略对照 Spike）
- **Spike 结论**：**`CONTINUE`** — 确定性复现率 100.0% (>=50%) 且 Guarded 恢复率 56.7% (<=95%，具 L1/L2/L3 阶梯区分度，暴露 L2 尾部埋藏主题截断与 L2 悬空行号两类真实短板)，满足继续推进条件。
- **一页失败分布图**：![10x3 Failure Distribution](spike-10x3-distribution.svg)

## 一、性能三元组（硬件 / 并发 / 输入长度分布）

| 维度 | 实测规格 |
|---|---|
| **硬件** | `AMD Ryzen 7 8745HS w/ Radeon 780M Graphics` (12 逻辑核) / RAM `9.7 GB` / `none (CPU-only ONNX light backend)` / `Linux 6.18.58.1-microsoft-standard-WSL2` / Python `3.14.4` / ORT `1.32.0` (`intra=1,inter=1`) |
| **并发** | `concurrency = 1`（顺序单 worker；同进程热态执行 30 格 × 3 遍 = 90 次真实评估） |
| **输入长度分布** | 30 格注入输入字符 `min=22 / P50=46.0 / P95=58623.9 / max=74200`；索引 `3963` 块（`light`），原始 `events.jsonl` `58559` 行 |

## 二、Kill Criteria 机械核验

| Kill 条件 | 实测值 | 判定 |
|---|---|---|
| 1) 失败确定性复现率（需 >= 50%，否则改 mock） | **`30 / 30`（100.0%）**（同条件双轮重跑逐格比对） | **√ 通过** |
| 2) 非平凡区分度（非仅重试一次且恢复率不可 > 95%） | Raw 恢复率 **`0.0%`** (`0/30`) → Guarded 恢复率 **`56.7%`** (`17/30`)，L1/L2/L3 阶梯区分明显 | **√ 通过** |

## 三、总指标对照（Raw v0.7.6 vs Guarded 多策略恢复）

| 指标 | Raw v0.7.6（无防护） | Guarded（多策略恢复） | 变化 |
|---|---:|---:|---:|
| **恢复成功率** | **0.0%** (`0/30`) | **56.7%** (`17/30`) | `+56.7%` |
| **未捕获崩溃数** | **17 / 30** (56.7%) | **0 / 30** (0.0%) | `-17` |
| **安全 Fail-Closed 数** | `0 / 30` | `9 / 30` | `+9` |
| **延迟 P50 / P95 (ms)** | `96.0 / 73170.4` | `2326.4 / 6947.9` | P95 `-66222.5 ms` |

## 四、10 任务 × 3 类失败恢复表（30 格逐格明细）

> 难度分层：`L1`（T01–T04 瞬时/局部可恢复）、`L2`（T05–T07 部分源持续故障 / Schema 漂移 / 尾部埋藏主题）、`L3`（T08–T10 全源持续宕机 / 100% 畸形流 / 5000 唯一词+响应体膨胀）。

| 任务 (难度) | `tool_timeout` Raw → Guarded | `malformed_json` Raw → Guarded | `context_overflow` Raw → Guarded |
|---|---|---|---|
| `T01` (L1) | × 崩溃 `F3_TOOL_TIMEOUT` → √ 恢复 (2559ms) | × 崩溃 `F1_TOOL_CALL_ERROR` → √ 恢复 (2316ms) | × 失败 `F4_CONTEXT_OVERFLOW` → √ 恢复 (2623ms) |
| `T02` (L1) | × 崩溃 `F3_TOOL_TIMEOUT` → √ 恢复 (2316ms) | × 崩溃 `F1_TOOL_CALL_ERROR` → √ 恢复 (2296ms) | × 失败 `F4_CONTEXT_OVERFLOW` → √ 恢复 (2307ms) |
| `T03` (L1) | × 崩溃 `F3_TOOL_TIMEOUT` → √ 恢复 (2452ms) | × 崩溃 `F1_TOOL_CALL_ERROR` → √ 恢复 (2337ms) | × 失败 `F4_CONTEXT_OVERFLOW` → √ 恢复 (2612ms) |
| `T04` (L1) | × 崩溃 `F3_TOOL_TIMEOUT` → √ 恢复 (2519ms) | × 崩溃 `F1_TOOL_CALL_ERROR` → √ 恢复 (1975ms) | × 失败 `F4_CONTEXT_OVERFLOW` → √ 恢复 (2649ms) |
| `T05` (L2) | × 崩溃 `F3_TOOL_TIMEOUT` → √ 恢复 (679ms) | × 失败 `F10_CITATION_UNGROUNDED` → × 失败 `F10_CITATION_UNGROUNDED` | × 失败 `F4_CONTEXT_OVERFLOW` → ! 安全降级 `F7_EMPTY_RETRIEVAL` |
| `T06` (L2) | × 崩溃 `F3_TOOL_TIMEOUT` → √ 恢复 (2047ms) | × 失败 `F10_CITATION_UNGROUNDED` → × 失败 `F10_CITATION_UNGROUNDED` | × 失败 `F4_CONTEXT_OVERFLOW` → ! 安全降级 `F7_EMPTY_RETRIEVAL` |
| `T07` (L2) | × 崩溃 `F3_TOOL_TIMEOUT` → √ 恢复 (542ms) | × 失败 `F10_CITATION_UNGROUNDED` → × 失败 `F10_CITATION_UNGROUNDED` | × 失败 `F4_CONTEXT_OVERFLOW` → ! 安全降级 `F7_EMPTY_RETRIEVAL` |
| `T08` (L3) | × 崩溃 `F3_TOOL_TIMEOUT` → ! 安全降级 `F3_TOOL_TIMEOUT` | × 崩溃 `F2_MALFORMED_JSON` → ! 安全降级 `F2_MALFORMED_JSON` | × 失败 `F4_CONTEXT_OVERFLOW` → × 失败 `F4_CONTEXT_OVERFLOW` |
| `T09` (L3) | × 崩溃 `F3_TOOL_TIMEOUT` → ! 安全降级 `F3_TOOL_TIMEOUT` | × 崩溃 `F2_MALFORMED_JSON` → ! 安全降级 `F2_MALFORMED_JSON` | × 失败 `F4_CONTEXT_OVERFLOW` → √ 恢复 (6306ms) |
| `T10` (L3) | × 崩溃 `F3_TOOL_TIMEOUT` → ! 安全降级 `F3_TOOL_TIMEOUT` | × 崩溃 `F2_MALFORMED_JSON` → ! 安全降级 `F2_MALFORMED_JSON` | × 失败 `F4_CONTEXT_OVERFLOW` → √ 恢复 (7473ms) |

## 五、按故障类与难度层汇总

| 故障类 | Raw 恢复率 (崩溃) | Guarded 恢复率 (崩溃 / 安全降级) | Guarded P50 / P95 (ms) |
|---|---:|---:|---:|
| `tool_timeout` | 0% (`0/10`, 崩 `10`) | **70%** (`7/10`, 崩 `0`, 降级 `3`) | `1362.8 / 2540.8` |
| `malformed_json` | 0% (`0/10`, 崩 `7`) | **40%** (`4/10`, 崩 `0`, 降级 `3`) | `2135.4 / 2619.2` |
| `context_overflow` | 0% (`0/10`, 崩 `0`) | **60%** (`6/10`, 崩 `0`, 降级 `3`) | `4013.4 / 8458.9` |

## 六、失败归因分布（Failure Taxonomy）与典型失败案例（>= 3 类）

| 主因失败码 | Raw 命中格数 | Guarded 命中格数 | 典型案例与根因 |
|---|---:|---:|---|
| `F3_TOOL_TIMEOUT` | 10 | 3 | L1 瞬时超时（Raw 崩溃 4/4 → Guarded 重试恢复 4/4）；L2 50% 分面持续超时（Guarded 靠分面隔离恢复）；L3 全源超时（Guarded 安全 Fail-Closed 3/3 不编造） |
| `F4_CONTEXT_OVERFLOW` | 10 | 1 | L1/L2/L3 超长输入导致 Raw 输出膨胀至 >70 KiB、P95 飙升；Guarded 靠去重+字节预算全部压回 <=60 KiB |
| `F1_TOOL_CALL_ERROR` | 4 | 0 | L1 混合畸形字符串导致 Raw 在 `r.get('text')` 处抛 `AttributeError` 崩溃（Guarded 行级隔离后 100% 恢复） |
| `F10_CITATION_UNGROUNDED` | 3 | 3 | L2 Schema 漂移注入越界行号 `srcLine=999999`：类型合法但实查悬空（揭示仅做类型校验不够，需在线行号边界校验） |
| `F2_MALFORMED_JSON` | 3 | 3 | L3 100% 畸形 JSONL 流（Raw 未捕获 `JSONDecodeError` 崩溃 3/3 → Guarded 捕获并安全 Fail-Closed 3/3） |
| `F7_EMPTY_RETRIEVAL` | 0 | 3 | L2 尾部埋藏主题（48 KiB 噪声前缀 + 真实 topic 在末尾）：Guarded 简单头部截断丢掉真实 topic 关键词导致检索空（暴露下一步需做 IDF/尾部保留压缩） |

## 七、一键重跑复现命令

```powershell
# 1) Spike 评测逻辑单测（无需模型与私有语料）
wsl -e bash -lc "cd /mnt/c/<repo>/eval && ~/recallloop-venv/bin/python -m unittest test_spike_10x3.py -v"

# 2) 10×3 确定性故障注入全量重跑（Raw + Guarded 双轮复现 + SVG 分布图）
powershell -NoProfile -ExecutionPolicy Bypass -File eval/run_spike.ps1 -RunName spike-repro
```
