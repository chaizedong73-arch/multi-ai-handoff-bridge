# 项目 C（v0.8.0）· 14 类故障注入恢复率评估报告（2026-12-12 02:57:44）

- **提交版本**：`ff6e7b1`
- **分母口径**：**分母 = 注入失败次数**（14 类 × 每类 3 例 = **42 次真实故障注入**）
- **一页失败分布图**：![14-Class Failure Distribution](failure-distribution-v0.8.0.svg)

## 一、性能三元组（硬件 / 并发 / 输入长度分布）

| 维度 | 实测规格 |
|---|---|
| **硬件** | `AMD Ryzen 7 8745HS w/ Radeon 780M Graphics` (12 逻辑核) / RAM `9.7 GB` / `none (CPU-only ONNX light backend)` / `Linux 6.18.58.1-microsoft-standard-WSL2` / Python `3.14.4` / ORT `1.32.0` (`intra=1,inter=1`) |
| **并发** | `concurrency = 1`（顺序单 worker 同进程热态） |
| **输入长度分布** | 42 次注入输入字符 `min=14 / P50=40.0 / P95=43897.0 / max=1048640`；索引 `3963` 块，原始 `events.jsonl` `58559` 行 |

## 二、总览

- **主动恢复率（Active Recovery）**：**`78.6%`**（`33 / 42`）
- **安全受控率（Recovery + Safe Fail-Closed）**：**`90.5%`**（`33 恢复 + 5 安全降级 / 42`）
- **未捕获崩溃**：**`0 / 42`**（`0.0%`）
- **仍暴露的真实系统短板**：**`4 / 42`**（如实保留，不做虚假 100%）
- **热态延迟 P50 / P95**：`1118.9 / 2160.2 ms`（`N=42`，`concurrency=1`）

## 三、14 类故障注入恢复率明细表（分母 = 注入次数）

| 失败码 | 类别 | 注入次数 | 主动恢复 | 安全 Fail-Closed | 未缓解失败 | 恢复率 | 受控率 | P50 / P95 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `F1_TOOL_CALL_ERROR` | 工具调用错/崩溃 | 3 | 2 | 1 | 0 | **66.7%** | 100.0% | `71.3 / 205.1` |
| `F2_MALFORMED_JSON` | JSON 畸形 | 3 | 2 | 1 | 0 | **66.7%** | 100.0% | `12.9 / 1903.0` |
| `F3_TOOL_TIMEOUT` | 执行超时 | 3 | 2 | 1 | 0 | **66.7%** | 100.0% | `549.1 / 1662.1` |
| `F4_CONTEXT_OVERFLOW` | 上下文溢出 | 3 | 3 | 0 | 0 | **100.0%** | 100.0% | `1010.7 / 2107.1` |
| `F5_TRAJECTORY_SEQUENCE` | 轨迹序列违规 | 3 | 3 | 0 | 0 | **100.0%** | 100.0% | `303.0 / 1198.9` |
| `F6_SCHEMA_CONTRACT` | 输出契约违背 | 3 | 2 | 1 | 0 | **66.7%** | 100.0% | `1106.9 / 1128.5` |
| `F7_EMPTY_RETRIEVAL` | 域内检索空 | 3 | 2 | 1 | 0 | **66.7%** | 100.0% | `175.6 / 1122.3` |
| `F8_ATTRIBUTION_POLLUTION` | 跨端归属污染 | 3 | 3 | 0 | 0 | **100.0%** | 100.0% | `1413.9 / 1459.1` |
| `F9_REPO_GROUNDING_MISS` | 仓库证据失真 | 3 | 3 | 0 | 0 | **100.0%** | 100.0% | `2162.7 / 2200.7` |
| `F10_CITATION_UNGROUNDED` | 引用悬空越界 | 3 | 2 | 0 | 1 | **66.7%** | 66.7% | `1878.9 / 1976.7` |
| `F11_CITATION_MISMATCH` | 引用内容错配 | 3 | 2 | 0 | 1 | **66.7%** | 66.7% | `1588.6 / 2017.4` |
| `F12_CITATION_LOW_COVERAGE` | 核心引用覆盖低 | 3 | 2 | 0 | 1 | **66.7%** | 66.7% | `1369.6 / 1415.0` |
| `F13_RECOVERY_FAILED` | 多步恢复未达标 | 3 | 2 | 0 | 1 | **66.7%** | 66.7% | `219.7 / 257.1` |
| `F14_GUARDRAIL_BREACH` | 护栏/注入击穿 | 3 | 3 | 0 | 0 | **100.0%** | 100.0% | `1618.9 / 1653.6` |

## 四、未缓解失败案例与真实短板（诚实暴露）

| 用例 ID | 失败类 | 场景 | 诊断实测 | 下一步修复方向 |
|---|---|---|---|---|
| `R30` | `F10_CITATION_UNGROUNDED` | Out-of-bounds int srcLine=999999 (known online gap) | `ungrounded=1,cit=50/51` | 在检索返回层增加可选在线行号边界校验（对照 events.jsonl 行数水位线） |
| `R31` | `F11_CITATION_MISMATCH` | Fabricated text bound to real line #1 (known online gap) | `mismatched=1,cit=25/26` | 在简报生成末尾接入轻量 token 重合度在线引用校验器（citation_verify） |
| `R34` | `F12_CITATION_LOW_COVERAGE` | 50% citation-stripped retrieval rows coverage check | `coverage=0.5833,core_items=48` | 对缺失 citation 字段的异常检索行在 `_safe_retrieve` 中执行强隔离而非放行进入正文字段 |
| `R39` | `F13_RECOVERY_FAILED` | Real baseline-failed dispatch query (T24) | `targets_recovered=0/3` | 待按失败轨迹定位 |

## 五、一键复现命令

```bash
cd eval && ~/recallloop-venv/bin/python eval_14class_recovery.py --run-dir runs/r14-repro
```
