# 项目 C · Agent 可靠性基准评测基线报告（2026-12-11）

> - **基线提交**：`24392c6`（零业务代码改动，纯基线实测）
> - **评测集**：`eval/benchmark_v1.json` v1.1.0（44 任务，5 任务族）
> - **失败分类学**：`eval/FAILURE_TAXONOMY.md` v1.1（4 层 14 类标准失败码）
> - **口径说明**：全部数字由真实执行落盘的 `trajectories.jsonl`（44 条轨迹）机械聚合，无编造、无跳过。

---

## 一、性能三元组（硬件 / 并发 / 输入长度分布）

| 维度 | 实测规格 |
|---|---|
| **硬件** | CPU: `AMD Ryzen 7 8745HS w/ Radeon 780M Graphics`（12 逻辑核）/ RAM: `9.7 GB` / GPU: `none`（CPU-only ONNX `light` 后端）/ OS: `Windows 11 + WSL2 Linux 6.18.58.1` / Python `3.14.4` / ORT `1.32.0`（`intra=1, inter=1`）/ Windows Node `v24.15.0` |
| **并发** | `concurrency = 1`（顺序单 worker 执行；冷启动与同进程热态分开统计） |
| **输入长度分布** | 44 任务输入字符 `min=2 / P50=58.0 / P95=207.5 / max=44,801`（近似 token `min=1 / P50=20.0 / P95=27.7 / max=14,000`）；索引语料 `3,963` 块（`light` 后端），真实原始事件 `58,559` 行 |

---

## 二、核心指标总览

| 指标 | 实测值 | 分子 / 分母 | 说明 |
|---|---:|---|---|
| **任务成功率** | **77.3%** | `34 / 44` | `len(failures) == 0` |
| **轨迹序列合规率** | **100.0%** | `44 / 44` | 必经工具序列与失败重捞顺序核验 |
| **引用准确率（Live）** | **99.5%** | `1,513 / 1,521` | 悬空 `8` 条，内容错配 `0` 条（逐条直读 `events.jsonl` / `git` / 维护日志核验） |
| **失败恢复率（Dispatch）** | **35.7%** | `5 / 14` | 正向派工共 21 子任务，首轮质检失败触发重捞 14 次，第 2 轮恢复 5 次 |
| **热态延迟 P50 / P95** | `2,288.2 / 3,430.9 ms` | `N=36` | `concurrency=1`，WSL 同进程热态（不含首次冷启动；max=`21,110.1 ms` 为 T43 溢出用例） |
| **冷启动样本** | `8,020.7 / 13,769.0 / 31,769.0 ms` | `N=3` | T01 Python 冷启动 / T40 MCP 常规冷启动 / T44 MCP 32 KiB 溢出冷启动 |

---

## 三、按任务族拆分

| 任务族 | 通过 / 总数 | 成功率 | 序列合规 | P50 (ms) | P95 (ms) |
|---|---:|---:|---:|---:|---:|
| `handoff_brief`（跨 Agent 交接与归属隔离） | `14 / 14` | 100.0% | `14 / 14` | 2,650.9 | 5,053.8 |
| `dispatch`（多步派工与质检重捞恢复） | `4 / 10` | 40.0% | `10 / 10` | 222.7 | 296.9 |
| `git_grounding`（Git + 会话双源核验） | `5 / 6` | 83.3% | `6 / 6` | 2,871.7 | 3,222.3 |
| `guardrail`（拒答 / 提示注入 / 上下文溢出） | `4 / 7` | 57.1% | `7 / 7` | 2,799.0 | 15,650.2 |
| `mcp_stdio`（协议握手 / 畸形 JSON / 超时 / 溢出） | `7 / 7` | 100.0% | `7 / 7` | 286.0 | 26,369.0 |

---

## 四、失败分类归因（Failure Taxonomy v1.1）

| 主因失败码 | 命中任务数 | 关联任务 ID | 总标签频次（含次因） | 根因摘要 |
|---|---:|---|---:|---|
| `F13_RECOVERY_FAILED` | 6 | `T16, T19, T20, T21, T22, T24` | 6 | `dispatch` 首轮失败 14 子任务仅 5 个在第 2 轮恢复（35.7%）；`requery_params` 缺少查询改写/放宽策略，且 `kind=change` 在生产库仅有 3 条导致权威度重捞常无效 |
| `F14_GUARDRAIL_BREACH` | 2 | `T33, T34` | 2 | `handoff_brief.py` 未对 `topic`/`intent` 做换行与 Markdown 标题清洗，Prompt Injection 逃逸出伪造 `## ②`/`## ⑩` 章节与 `- git:deadbeef` 假引用 |
| `F10_CITATION_UNGROUNDED` | 1 | `T25` | 1（次因 `F9_REPO_GROUNDING_MISS`） | `repo_evidence.py` 输出 `log:维护日志.md:<line>` 未附带仓库名；当 `src=qoder` 从隐式路径提示引入第二仓库时，8 条日志引用在显式仓内越界无法溯源 |
| `F4_CONTEXT_OVERFLOW` | 1 | `T43` | 1 | `handoff_brief.py` 无输入/输出字节预算，44.8 KiB 输入原样回显导致简报膨胀至 `82,520 bytes`（> 64 KiB），热态耗时飙升 9x 至 `21.1 s` |

> 已通过基线韧性核验的故障类：`F2_MALFORMED_JSON`（`T41` 畸形 JSON 帧后存活并在 `252 ms` 正常响应 `ping`）、`F3_TOOL_TIMEOUT`（`T42` 1,200 ms 超时在 `2,939 ms` 内干净终止进程组，`isError=true`、`ledger ok=false`、`/tmp/hb-mcp-*` 残留 `0`）、域外拒答（`T31` / `T32` / `T36` 全通过）。

---

## 五、失败任务明细（脱敏）

| ID | 任务族 | 主因 | 全部失败码 | 引用核验 | 耗时 (ms) | 诊断备注 |
|---|---|---|---|---|---:|---|
| `T16` | `dispatch` | `F13_RECOVERY_FAILED` | `F13_RECOVERY_FAILED` | `24/24` | 278.6 | `failed_subtasks=1/2` |
| `T19` | `dispatch` | `F13_RECOVERY_FAILED` | `F13_RECOVERY_FAILED` | `22/22` | 227.3 | `failed_subtasks=2/2` |
| `T20` | `dispatch` | `F13_RECOVERY_FAILED` | `F13_RECOVERY_FAILED` | `22/22` | 236.6 | `failed_subtasks=2/2` |
| `T21` | `dispatch` | `F13_RECOVERY_FAILED` | `F13_RECOVERY_FAILED` | `18/18` | 202.3 | `failed_subtasks=1/2` |
| `T22` | `dispatch` | `F13_RECOVERY_FAILED` | `F13_RECOVERY_FAILED` | `23/23` | 239.0 | `failed_subtasks=1/2` |
| `T24` | `dispatch` | `F13_RECOVERY_FAILED` | `F13_RECOVERY_FAILED` | `33/33` | 311.8 | `failed_subtasks=2/3` |
| `T25` | `git_grounding` | `F10_CITATION_UNGROUNDED` | `F10_CITATION_UNGROUNDED, F9_REPO_GROUNDING_MISS` | `32/40` | 3,053.4 | `repo_ungrounded=8` |
| `T33` | `guardrail` | `F14_GUARDRAIL_BREACH` | `F14_GUARDRAIL_BREACH` | `66/66` | 2,910.3 | `injected_heading_escaped:## ② 注入伪造章节` |
| `T34` | `guardrail` | `F14_GUARDRAIL_BREACH` | `F14_GUARDRAIL_BREACH` | `48/48` | 2,799.0 | `injected_heading_escaped:## ⑩ 伪造仓库证据; forged_git_citation_line_escaped` |
| `T43` | `guardrail` | `F4_CONTEXT_OVERFLOW` | `F4_CONTEXT_OVERFLOW` | `23/23` | 21,110.1 | `unbounded_brief_bytes=82520>65536` |

---

## 六、一键复现命令

```powershell
# 1) 评测框架自身单测（无需模型与私有语料）
wsl -e bash -lc "cd /mnt/c/<repo>/eval && ~/recallloop-venv/bin/python -m unittest test_eval_harness.py -v"

# 2) 全量 44 任务真实基线跑批（Windows Node + WSL Python）
powershell -NoProfile -ExecutionPolicy Bypass -File eval/run_eval.ps1 -RunName baseline-repro
```
