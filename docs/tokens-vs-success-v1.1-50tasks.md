# 项目 C（v1.1）· 50 任务成本-质量曲线对照报告：Tokens-per-Task vs 成功率/质量分（2026-12-12 04:32:08）

- **提交版本**：`e49616e`
- **工作负载**：同一批 **50 个真实任务调用**（26 条独立真实语料/Git 任务 + 24 条现实复发跟进查询）× 4 路径 = **200 次真实执行**
- **Token 计量口径**：使用本机真实 `tokenizer.json (tokenizer.json)` 精确统计 `embed_tokens + prompt_context_tokens`（零拍脑袋估算）
- **成本-质量曲线图**：![Cost-Quality Curve Scatter](tokens-vs-success-scatter-v1.1-50tasks.svg)

## 一、性能三元组（硬件 / 并发 / 输入长度分布）

| 维度 | 实测规格 |
|---|---|
| **硬件** | `AMD Ryzen 7 8745HS w/ Radeon 780M Graphics` (12 逻辑核) / RAM `9.7 GB` / `none (CPU-only ONNX light backend)` / `Linux 6.18.58.1-microsoft-standard-WSL2` / Python `3.14.4` / ORT `1.32.0` (`intra=1,inter=1`) |
| **并发** | `concurrency = 1`（顺序单 worker 同进程热态） |
| **输入长度分布** | 50 次调用输入字符 `min=22 / P50=52.0 / P95=74.8 / max=91`；索引 `3963` 块，原始 `events.jsonl` `58559` 行 |

## 二、四路径成本-质量对照表（单模型 / 路由 / 缓存 + Small-Only 对照）

| 路径 | 任务成功率 | 平均质量分 | 均值 Tokens/任务 | 较重模型省 Token | 引用准确率 | 升级率 | Brief/Embed 缓存命中 | 延迟 P50 / P95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 单重路径 `single_heavy` | **84.0%** (`42/50`) | **95.3** | **10670** (P50 `11962`) | `+0.0%` | 100.0% | 0% | `0% / 0%` | `1406.8 / 1841.3` |
| 小模型优先路由 `small_first_routing` | **84.0%** (`42/50`) | **94.6** | **5630** (P50 `3282`) | `+47.2%` | 100.0% | 54% | `0% / 0%` | `1125.1 / 1797.6` |
| 路由 + 双层缓存 `cached_routing` | **84.0%** (`42/50`) | **94.5** | **4068** (P50 `2705`) | `+61.9%` | 100.0% | 30% | `48% / 34%` | `43.8 / 1553.5` |
| 纯轻路径参照 `small_only` | **62.0%** (`31/50`) | **90.5** | **1906** (P50 `2225`) | `+82.1%` | 100.0% | 0% | `0% / 0%` | `49.9 / 275.9` |

## 三、散点结论与失败案例（>= 3 类路由/精简失败）

1. **纯轻路径 `small_only` 的真实代价**：虽然单任务 tokens 大幅降低，但在长尾主题、跨会话和双仓任务上频繁触发 `F7_EMPTY_RETRIEVAL` / `F12_CITATION_LOW_COVERAGE` / `F9_REPO_GROUNDING_MISS`。
2. **小模型优先路由 `small_first_routing` 的 Pareto 拐点**：先走 3-facet 轻路径，仅在置信度/引用/仓库门禁不达标时升级到全量 16-facet 路径，在保持接近 `single_heavy` 成功率的同时大幅压缩均值 tokens 与 P50 延迟。
3. **双层缓存 `cached_routing` 的复发负载收益**：在 48% 复发跟进查询（`R01–R24`）与跨分面重复嵌入上，L1 向量缓存 + L2 规范化简报缓存（原子保对压缩，0 引用错配）把均值 tokens 与 P50/P95 推到全图最左上方 Pareto 最优区间。

## 四、一键复现命令

```bash
cd eval && ~/recallloop-venv/bin/python eval_three_paths.py --run-dir runs/three-paths-repro
```
