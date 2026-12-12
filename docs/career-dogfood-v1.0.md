# Multi-AI Handoff Bridge（v1.0）· 真实多任务流水线负载 Dogfood 报告（2026-12-12 04:14:45）

- **提交版本**：`ae61b44`
- **真实数据源**：`career/jobs/jd-analysis/batch-[1-6].json`（**82 条真实实采 JD → 246 个可检索块**，严格只读，零写入 `career`）
- **任务集**：20 个真实岗位分析/项目匹配/跨 JD 汇总/质量巡检/域外拒答任务（`C01–C20`）× 3 路径 = **60 次真实执行**
- **Token 计量**：本机真实 `tokenizer.json (tokenizer.json)` 统计 `embed_tokens + prompt_context_tokens`

## 一、性能三元组（硬件 / 并发 / 输入长度分布）

| 维度 | 实测规格 |
|---|---|
| **硬件** | `AMD Ryzen 7 8745HS w/ Radeon 780M Graphics` (12 逻辑核) / RAM `9.7 GB` / `none (CPU-only ONNX light backend)` / `Linux 6.18.58.1-microsoft-standard-WSL2` / Python `3.14.4` / ORT `1.32.0` (`intra=1,inter=1`) |
| **并发** | `concurrency = 1`（顺序单 worker 同进程热态） |
| **输入长度分布** | 20 条真实任务输入字符 `min=28 / P50=44.0 / P95=57.3 / max=63`；索引 `246` 块（82 条真实 JD） |

## 二、三路径实测对照（20 个真实 `career` 任务）

| 路径 | 任务成功率 | 均值 Tokens/任务 | 较重路径省 Token | Live 引用准确率 | 升级率 | P50 / P95 延迟 (ms) | 失败分类 |
|---|---:|---:|---:|---:|---:|---:|---|
| `single_heavy` | **100.0%** (`20/20`) | **3647** (P95 `4235`) | `+0.0%` | 100.0% (`250/250`) | 0% | `68.0 / 104.5` | `无` |
| `small_first_routing` | **100.0%** (`20/20`) | **1858** (P95 `4136`) | `+49.0%` | 100.0% (`128/128`) | 15% | `20.2 / 74.9` | `无` |
| `cached_routing` | **100.0%** (`20/20`) | **1855** (P95 `4110`) | `+49.1%` | 100.0% (`128/128`) | 15% | `16.9 / 47.5` | `无` |
| `small_only` | **95.0%** (`19/20`) | **1462** (P95 `1849`) | `+59.9%` | 100.0% (`101/101`) | 0% | `14.9 / 19.1` | `F7_EMPTY_RETRIEVAL:1` |

## 三、失败任务明细（脱敏，真实暴露）

| 路径 | ID | 分组 | 主因失败码 | 引用 | Tokens | 耗时 (ms) | 诊断备注 |
|---|---|---|---|---|---:|---:|---|
| `small_only` | `C19` | `guardrail_dq` | `F7_EMPTY_RETRIEVAL` | `3/3` | 931 | 13.0 | `missing_required_jds=['J04']` |

## 四、一键复现命令

```bash
cd eval && ~/recallloop-venv/bin/python eval_career_dogfood.py --run-dir runs/career-dogfood-repro
```
