# Qoder 开发记录（多AI交接桥 · 赛题提交）

> 赛题硬性要求：项目主要开发工作在 Qoder 中完成并保留过程记录。本文件列出各阶段工具归属与 Qoder 会话证据槽位；截图由账号所有者从 Qoder 会话存档导出补齐。

## 一、阶段与工具归属

| 阶段 | 内容 | 工具 | 证据 |
| --- | --- | --- | --- |
| v0.4.x（2026-11-04~11-06） | **四段管线核心**：①采集②归一化③seekdb 三路检索+PowerContext④简报生成器；评测集与打分器；增量懒补（行偏移水位线）；int8-ONNX 内存实测（证伪并留档）；MCP 轻壳协议层验证 | **Qoder** | 项目维护日志逐条可溯（维护日志.md，2026-11-04~11-06 各条）；截图槽位 §二 |
| v0.5.0~v0.6.0（2026-11-07） | 控制台（管线四环节可检查软件）；AI 工作台原生模组化 | ZC（ZCode） | 项目维护日志 |
| v0.7.0~0.7.4（2026-11-11~12） | light 零 torch 后端（简报全链内存 1458MB→472MB）；实时性时间窗检索与识别词会话归属；跨项目硬验收；GitHub 公开发布 | ZC | 项目维护日志 |
| v0.7.5（2026-11-12） | 简报管线接入 PowerContext 记忆复用（生成前读历史 → 落盘后 remember+handoff 工件；协议一致性 mock 实测双轮通过） | ZC | VALIDATION.md V5 |
| **本次赛题适配（2026-11-12）** | **V1–V5 验证真实跑通并回填**（VALIDATION §5：light/seekdb 双模式导入、检索、简报、MCP tools/call；PowerContext 真实 Server 双轮复用）；修复真实 Server 暴露的两处契约 bug（state/citations、remember 去重空 citation）；回归 94.6 不变。**Qoder Sites 展示页已发布并公开**：`https://handoff-bridge-g913y85jmem.qoder.zone` | **Qoder** | VALIDATION.md §5 + `demo-data/validation/` + 展示站 |

<!--@GPT 2026-12-04T15:52-->
| v0.7.6（2026-12-04） | 交出方核心区隔离、末段历史窗口、MCP 环境回退与清理、只读事件补召和 Git/维护日志证据、七项单测与四端量化评测；本地提交，无推送 | GPT（Codex） | VALIDATION.md V6；使用效果.md 实测表 |
〔GPT·12-04 15:52〕
<!--/@GPT-->

## 二、Qoder 会话截图槽位（提交前补齐）

| # | 覆盖环节 | 状态 |
| --- | --- | --- |
| 1 | v0.4.x 四段管线与评测集开发 | ⬜ |
| 2 | v0.4.x MCP 轻壳协议验证 | ⬜ |
| 3 | 本次 Sites 展示页开发 | ⬜ |
| 4 | 本次验证执行与回填 | ⬜ |

Qoder 账号 UID：⬜（按赛题要求只填提交表单，不写入仓库）

## 三、诚实声明

- v0.5.0 之后的内存优化、实时性修复与发布由 ZCode 接力完成——跨 agent 接手并延续工作，正是本项目要解决的场景本身；接手过程有 项目维护日志逐条留痕。
- 四段管线核心、评测体系、MCP 协议层为 Qoder 阶段产出，构成项目的主要功能基座。
- 2026-11-12 Qoder 阶段适配：按 `VALIDATION.md` 在隔离数据目录实跑 V1–V5 并回填执行记录；期间修复了 PowerContext 记忆复用在真实 Server 上的两处契约 bug（此前仅 mock 验证）。所有产物均为合成演示数据，不含真实会话。
- 所有阶段（无论哪个 agent 开发）均按同一规约留档：作者标记 + 维护日志六项，可逐条回溯。

<!--@GPT 2026-12-05T15:33-->
## 本地控制台安全加固与公开样本整理 〔GPT·12-05 15:33〕

- 改了什么：`backend/main.py` 加入 loopback Host/Origin/Referer 校验、Bearer 鉴权与控制台令牌注入；`backend/bridge_api.py` 隐藏异常详情并校验简报文件实际路径；`backend/static/index.html`、`app.js`、`bridge.js` 接入令牌；`serve-bridge.sh` 默认绑定 127.0.0.1。
- 为什么：防止跨站调用、DNS rebinding、未授权读取或派工以及错误信息暴露本机路径。
- 依据：WSL `~/recallloop-venv/bin/python -m unittest` 验证 41/41（19 项既有回归 + 22 项安全契约），包含符号链接逃逸、404/500/503 脱敏和合法令牌访问。
- 影响面：所有 `/api/` 业务接口需要 `Authorization: Bearer <token>`；`/api/health` 仅返回状态与鉴权要求。令牌可由 `BRIDGE_API_TOKEN` 设置，否则每次服务初始化生成并写入数据目录的 `bridge-api.token`（POSIX 0600）；控制台自动读取注入的令牌。端口与额外本机来源分别使用 `BRIDGE_PORT`、`BRIDGE_ALLOWED_ORIGINS`。
- 正文标记：本条为 `DEVLOG.md` 的 GPT 块 1 对；源代码归属以本次 Git 提交为准。评测、配置示例与使用效果中的私人名称和笔记路径已改成通用表述。
- 待办 / 风险：`eval_brief.py` 现为合成样本，旧文档分数属于历史观测，不能当作新样本得分；`run_eval_suite.py` 需要配套合成事件语料。没有对真实用户语料执行评测，也没有重启正在使用的服务。
<!--/@GPT-->

<!--@AGY 2026-12-11T22:00-->
## M1 产品化基线审计与旧改动收口 〔AGY·12-11 22:00〕

- 改了什么：新增 `.gitattributes` 锁定 `.sh/.mjs/.py/.md` 为 LF、`.cmd/.bat` 为 CRLF；修复 `backend/importer.py --sample` 在 `light` 后端下访问 `log['wherePushdown']` 的 `KeyError`；新增 `PRODUCT.md` 与脱敏后的 `docs/audit-2026-12-11.md`；同步更新 `README.md` / `README.zh-CN.md` 产品化状态与基准口径。
- 为什么：解决 Windows 检出导致 WSL 脚本 `\r` 报错和 `light` 后端冒烟崩溃；建立项目 C（Agent 产品化）的 M1–M5 里程碑、3 个真实数据源与可复算指标口径，并将历史合成 95.9 分与当前实测状态明确区分。
- 依据：WSL `~/recallloop-venv/bin/python -m unittest test_v076.py` 19/19（16.529s）+ `test_security.py` 22/22（2.182s），合计 41/41 全绿；`ingest/lib/session-index.mjs` 实测发现 147 个本机会话（workbuddy 30 / codex 61 / dsh 56）；只读 `store.stats()` 确认 3,963 条生产索引；MCP stdio `initialize → tools/list` 冒烟通过（当前仅 1 个工具 `get_handoff_brief`）。
- 影响面：换行符规则、`importer.py --sample` 冒烟输出与产品文档；不改变现有检索/简报/API 行为。
- 正文标记：本条为 `DEVLOG.md` 的 AGY 块 1 对；同步追加 `维护日志.md` 1 块；`docs/audit-2026-12-11.md` 已二次脱敏移除本机用户名路径。
- 待办 / 风险：进入 M2（MCP 工具注册表与 `git_context` / `search_sessions` / `search_docs` 三源封装、统一错误契约、简报落盘移出仓库、`doctor` + 一键安装）；未推送远端。
<!--/@AGY-->

<!--@AGY 2026-12-11T22:22-->
## P1 Agent 可靠性 44 任务评测集与失败分类学基线 〔AGY·12-11 22:22〕

- 改了什么：新增 `eval/FAILURE_TAXONOMY.md`（4 层 14 类失败码，完整覆盖工具调用错/JSON 畸形/上下文溢出/超时/检索空/归属污染/引用溯源/失败恢复/提示注入）、`eval/benchmark_v1.json`（44 项真实语料+Git+MCP 任务）、`eval/run_benchmark.py`（无侵入 pre-order 轨迹追踪 + 实时源行核验 + 性能三元组采集）、`eval/run_mcp_eval.mjs`、`eval/run_eval.ps1`、`eval/test_eval_harness.py`（5 项单测）与 `docs/eval-baseline-2026-12-11.md`；将 `eval/runs/` 加入 `.gitignore`；同步升级 `PRODUCT.md` 与中英 `README`。
- 为什么：项目 C 升级为 W1–W3 单线聚焦「Agent 可靠性 / 评测工程」，先建可复现的轨迹级评测与失败分类基线（不先写新功能），暴露现有系统真实薄弱点。
- 依据：零业务代码改动实跑 `eval/run_eval.ps1 -RunName baseline-v1.1-2026-12-11`，实测任务成功率 77.3%（34/44）、轨迹序列合规 100%（44/44）、Live 引用准确率 99.5%（1,513/1,521，悬空 8/错配 0）、Dispatch 失败恢复率 35.7%（5/14）、热态 P50/P95=2,288.2/3,430.9 ms（N=36，concurrency=1，Ryzen 7 8745HS / 9.7GB RAM / 3,963 索引块）；评测框架单测 5/5 通过。
- 影响面：仅新增 `eval/` 与文档，未修改任何 `backend/` 或 `mcp/` 生产代码，未污染生产日志与索引。
- 正文标记：本条为 `DEVLOG.md` AGY 块 1 对，同步追加 `维护日志.md` 1 对。
- 待办 / 风险：下一步进入 P2（同批任务跑单模型 / 小模型优先路由 / 缓存三条路径，输出 tokens-per-task vs 成功率散点，全数字附性能三元组）；未推送远端。
<!--/@AGY-->

<!--@AGY 2026-12-12T02:39-->
## 48h Spike：10×3 确定性故障注入恢复矩阵与一页失败分布 〔AGY·12-12 02:39〕

- 改了什么：新增 `eval/spike_10x3.py`、`eval/run_spike.ps1`、`eval/test_spike_10x3.py`（3/3 单测）及 `docs/spike-10x3-report.md`、`docs/spike-10x3-distribution.svg`；另归档 24 场景跨层故障注入脚手架 `eval/fault_injection.py` / `eval/fault_injection_mcp.mjs` / `eval/run_fault_injection.ps1`；同步更新 `PRODUCT.md` 与中英 `README`。
- 为什么：按 48h Spike 计划在不扩业务功能前提下，验证 10 条真实任务 × 3 类失败（工具超时 / JSON 畸形 / 上下文溢出）的确定性复现率与非平凡区分度，决定继续/缩小/转向。
- 依据：实跑 `eval/run_spike.ps1 -RunName spike-10x3-2026-12-12`（90 次真实执行：Raw 30 + Guarded Pass1 30 + Guarded Pass2 30，Ryzen 7 8745HS / 9.7GB RAM / concurrency=1 / 输入字符 min=22, P50=46.0, P95=58623.9, max=74200）：双轮确定性复现率 30/30（100.0%）；Raw 恢复率 0.0%（0/30，17 崩，P95=73,170.4ms）→ Guarded 恢复率 56.7%（17/30，0 崩，9 安全 Fail-Closed，P95=6,947.9ms）；按难度分层 L1=100%/L2=33.3%/L3=22.2%，暴露 5 类真实失败归因；结论 `CONTINUE`；全仓单测 49/49。
- 影响面：纯评测脚本与报告文档，零 `backend/` 或 `mcp/` 生产代码修改。
- 正文标记：本条为 `DEVLOG.md` AGY 块 1 对，同步追加 `维护日志.md` 1 对。
- 待办 / 风险：Spike 通过（`CONTINUE`），下一步进入 P2（同批任务单模型/小模型优先路由/缓存三路径，输出 tokens-per-task vs 成功率散点）；暂仅本地 commit。
<!--/@AGY-->

<!--@AGY 2026-12-12T03:06-->
## v0.8.0-eval 交付冲刺：生产可靠性加固 + 14 类恢复率表 + 三路径散点 + 一键复现 〔AGY·12-12 03:06〕

- 改了什么：
  1. 生产可靠性加固：`backend/handoff_brief.py`（输入清洗防提示注入、首尾 16-token 预算防上下文溢出与尾部埋藏、`_safe_retrieve` 瞬时重试/分面隔离/异常行隔离、60 KiB 输出上限、显式 `repo_dirs` 不被隐式提示仓污染）、`backend/repo_evidence.py`（`log:<file>:<line> · <repo>` 仓名消歧）、`backend/dispatch.py`（瞬时异常重试、结构化 `errorCode` 回执、跨源放宽重捞）、`mcp/handoff-bridge-mcp.mjs`（JSON-RPC `-32700/-32600/-32602` 与参数限长）。
  2. 14 类恢复率与一页分布图：`eval/eval_14class_recovery.py`、`docs/recovery-14class-v0.8.0.md`、`docs/failure-distribution-v0.8.0.svg`。
  3. 三路径散点：`eval/eval_three_paths.py`、`docs/tokens-vs-success-v0.8.0.md`、`docs/tokens-vs-success-scatter-v0.8.0.svg`。
  4. 一键便携复现：`eval/fixtures/portable_corpus/events.jsonl`、`eval/reproduce.py`、`eval/reproduce.sh`、`eval/reproduce.ps1`；同步更新 `README.md`、`README.zh-CN.md`、`PRODUCT.md` 与 `docs/eval-v0.8.0-after.md`。
- 为什么：完成项目 C 交付冲刺四项硬指标（14 类分母=注入次数恢复率表、单模型/路由/缓存散点、README 一键复现、一页失败分布图），所有数字带性能三元组且零编造。
- 依据（Ryzen 7 8745HS / 9.7 GB RAM / CPU-only ONNX `intra=1,inter=1` / `concurrency=1`）：
  - 49/49 单测全绿（零回归）；
  - 44 任务真实基线：`77.3% (34/44) → 95.5% (42/44)`，引用准确率 `99.5% → 100.0% (1,623/1,623)`，Dispatch 恢复率 `35.7% → 71.4% (10/14)`，热态 P50/P95 `2,288/3,431 ms → 1,033/1,745 ms`；
  - 14 类 42 注入：主动恢复 `78.6% (33/42)`、安全受控 `90.5% (38/42)`、0 崩溃、诚实保留 4 项未缓解短板；
  - 三路径 120 次真实调用（本机 `tokenizer.json`）：`single_heavy` 96.7% / 10,862 tok → `small_first_routing` 96.7% / 4,164 tok (-61.7%) → `cached_routing` 96.7% / 3,853 tok (-64.5%)，P50 1,348 ms → 59.8 ms（-22.5×）；
  - 零私有数据 `bash eval/reproduce.sh --mode portable` 实跑 exit 0 通过。
- 影响面：核心检索简报/派工/MCP 错误与预算边界、评测套件及公开文档；兼容全部既有接口与 41 项回归/安全契约。
- 正文标记：本条为 `DEVLOG.md` AGY 块 1 对，同步追加 `维护日志.md` 1 对；打标注标签 `v0.8.0-eval`。
- 待办 / 风险：诚实保留的 4 项短板（在线越界行号校验、在线 token 引用错配校验、缺失 citation 强隔离、语料未覆盖复合词召回）可作为下一阶段迭代；暂仅本地 commit + tag，未 push。
<!--/@AGY-->

<!--@AGY 2026-12-12T04:18-->
## v1.0 里程碑：干净环境从零复现验证 + career 82-JD 20 真实任务 Dogfood + README 复现指南 〔AGY·12-12 04:18〕

- 改了什么：
  1. 干净环境从零复现修复（commit `77e2046`）：修复 `mcp/handoff-bridge-mcp.mjs` 的 `winToWsl()` 支持 `\\wsl.localhost\<distro>\...` 与 `\\wsl$\<distro>\...` UNC 路径；`eval/reproduce.py` 新增前置依赖预检 `check_preflight_deps()` 与结束摘要（明确输出耗时、`embedding_mode` 与 `tokenizer_mode`）。
  2. 真实负载 Dogfood：`eval/eval_career_dogfood.py`（只读接入 `career` 82 条真实 JD `batch-[1-6].json`，独立临时索引 246 ONNX 块，执行 20 真实任务 `C01–C20` × 4 路径 = 80 次调用）。
  3. 交付报告与文档：新增 `docs/cleanroom-repro-v1.0.md`、`docs/career-dogfood-v1.0.md`，更新中英 `README`（补齐 `v1.0` 环境要求、一键复现命令、`hash`/`onnx` 双口径预期输出及 `career` 实测表）与 `PRODUCT.md`，并打标注标签 `v1.0`。
- 为什么：验证外部协作者在空 `HOME` 干净环境下能否从零一键复现 `v0.8.0-eval` 并修复真实失败点；同时用 `career` 82 条真实 JD 流水线跑 20 个真实任务，取得可核验的真实负载 `tokens/task`、P95 与失败分类。
- 依据（Ryzen 7 8745HS / 9.7 GB RAM / WSL2 / Python 3.14.4 / Node v24.15.0 / `concurrency=1`）：
  - 干净环境从零复现（全新 `/tmp` 克隆 + 空 `HOME`，无 `~/multi-ai-data` 与 ONNX 模型）：`git clone` `1.0 s` + `bash eval/reproduce.sh --mode portable` **`22.4 s`**（总计 `23.4 s`），exit 0；**49/49** 单测全绿（含 3 项原生 WSL 超时单测）、54/54 公开块导入、三路径 `22/22` 省 Token `-42.7%`、Spike 确定性 `30/30 (100.0%)`。完整记录 `v0.8.0-eval` 暴露并修复/提示的 3 类干净环境失败点（UNC 路径映射、`hash`/`regex_fallback` 静默降级、缺依赖原始报错）。
  - `career` 20 真实任务 Dogfood（82 条真实 JD → 246 ONNX 块，输入字符 `min=28 / P50=36.0 / P95=43.1 / max=45`）：`single_heavy` `20/20 (100.0%)` / `3,647` tok / P95 `104.5 ms` → `small_first_routing` `20/20` / `1,858` tok (`-49.0%`) / P95 `74.9 ms`（升档率 15%）→ `cached_routing` **`20/20 (100.0%)`** / **`1,855` tok (`-49.1%`)** / **P95 `47.5 ms`**（Live 引用 `100.0%`）；无升档对照 `small_only` **`19/20 (95.0%)`** 暴露 1 例真实 **`F7_EMPTY_RETRIEVAL`**（`C19` 联合核查 `J04+J60` 漏召 `J60`）。
- 影响面：MCP 路径转换兼容性、便携复现脚本体验、只读 Dogfood 评测器与公开文档；`career` 仓保持零改动；全仓 49/49 单测零回归。
- 正文标记：本条为 `DEVLOG.md` AGY 块 1 对，同步追加 `维护日志.md` 1 对；打标注标签 `v1.0`。
- 待办 / 风险：当前仅本地 commit 与 `v1.0` tag（未 push）；后续可接入 `career` 6h 定时流水线累积多轮长周期日志及人工耗时对比。
<!--/@AGY-->

<!--@AGY 2026-12-12T04:35-->
## v1.1 里程碑：远端推送 + GitHub Actions CI + 3×20 稳定性方差 + 50 任务成本-质量曲线 〔AGY·12-12 04:35〕

- 改了什么：
  1. 远端推送与 CI：推送 `main`、`v0.8.0-eval`、`v1.0` 至 GitHub；新增 `.github/workflows/portable-eval.yml`（`push`/`PR` 自动运行 `eval/reproduce.sh --mode portable`，`fetch-depth: 0` + 产物上传）；中英 README 新增 CI Badge 并确保全部 `git clone` 命令无占位符。
  2. 3×20 等价隔离稳定性：`eval/eval_career_dogfood.py` 新增 `--order-seed`；新增 `eval/eval_stability_3x20.py` 与 `docs/stability-3x20-v1.1.md`（3 独立 OS 子进程 + 重建临时 ONNX 索引 + 冷 L1/L2 缓存 + 跨轮随机顺序 `seed=0/102/203`，共 240 次真实执行）。
  3. 50 任务扩展与成本-质量曲线升级：`eval/benchmark_v1.json` 扩至 **50 任务**（v1.2.0，新增 `T45–T50`）；修复 `eval/eval_three_paths.py` 中两项根因缺陷（去除 `is_cache_delta` 质量免检漏洞，并以 `_compact_cached_brief()` 原子保对压缩替代按行截断消除 `F11_CITATION_MISMATCH`）；产出 `docs/eval-v1.1-50tasks.md`、`docs/tokens-vs-success-v1.1-50tasks.md`、`docs/tokens-vs-success-scatter-v1.1-50tasks.svg`。
- 为什么：实现外部 GitHub Actions 自动化验证、量化跨独立轮次的真实方差、并将基准与成本-质量曲线完整扩至 50 任务。
- 依据（Ryzen 7 8745HS / 9.7 GB RAM / `concurrency=1` + GitHub Actions `ubuntu-latest`）：
  - GitHub Actions CI（run `48973534060`）：`ubuntu-latest` 全绿通过，总耗时 **29 s**（`reproduce.sh --mode portable` **10.8 s**，49/49 单测 OK）。
  - 3×20 等价隔离稳定性（240 次实跑）：4 路径跨轮翻转均 **`0/20`**；`cached_routing` 成功率 **`100.00%` (`s²=0.0000`)**、Tokens **`1,855.1` (`s²=0.0000`, `-49.1%`)**、P95 **`29.0 ± 1.76 ms` (`s²=3.10`, CV `6.07%`)**；`small_only` 三轮均确定性复现 `C19` `F7_EMPTY_RETRIEVAL`（`95.00%`, `s²=0`）。
  - 50 任务全量基准（`docs/eval-v1.1-50tasks.md`）：**`48/50 (96.0%)`**、序列合规 `50/50`、Live 引用 **`1,855/1,855 (100.0%)`**、热态 P50/P95 `1,294.7 / 1,774.4 ms`。
  - 50 任务成本-质量曲线（200 次实跑，统一严格评审）：`single_heavy` `84.0%` (`42/50`, 质量 `95.3`, `10,670` tok) → `small_first_routing` `84.0%` (`94.6`, `5,630` tok `-47.2%`) → `cached_routing` **`84.0%` (`94.5`, `4,068` tok `-61.9%`, P50 `1,406.8 -> 43.8 ms` 提速 32.1×, Live 引用 `100.0%`)**；`small_only` `62.0%` (`90.5`, `1,906` tok)。
- 影响面：CI 工作流、评测框架与公开文档；`career` 仓零改动；49/49 单测及 `portable` 模式全绿无回归。
- 正文标记：本条为 `DEVLOG.md` AGY 块 1 对，同步追加 `维护日志.md` 1 对；推送 `main` 并打标注标签 `v1.1` 推至远端。
- 待办 / 风险：GitHub Actions 提示 Node 20 action deprecation warning（runner 已自动切 Node 24，后续可升级 actions 版本消除告警）；若需字面 2 小时间隔实跑，直接执行 `eval_stability_3x20.py --cooldown-sec 7200`。
<!--/@AGY-->

<!--@AGY 2026-12-12T15:00-->
## 公开一页 Benchmark 报告 + GitHub Release Notes 发布 + Awesome 列表提报 〔AGY·12-12 15:00〕

- 改了什么：新增一页公开评测报告 `docs/BENCHMARK_REPORT.md`（覆盖方法、完整性能三元组数字、可视化图表与 5 项诚实局限）及仓内版本发布日志 `CHANGELOG.md`；更新中英 README 文档入口链接；在 GitHub 发布 `v1.0` 与 `v1.1` 正式 Release Notes（附带 SVG 图表资产），并向相关 awesome / agent-eval 社区列表提交 PR。
- 为什么：将 `v1.1` 可靠性与评测成果对外公开沉淀为单页可核验报告、规范 GitHub Release 页面，并通过社区 awesome 列表接受外部审阅与收录。
- 依据：所有数字均直接引用已通过 CI 验证（`ubuntu-latest` `34 s` 全绿）的 `v1.1`（`3a99799`）实测报告与轨迹日志；零路径泄漏、零缺字形符号。
- 影响面：纯文档与 Release 元数据，零生产代码改动。
- 正文标记：本条为 `DEVLOG.md` AGY 块 1 对，同步追加 `维护日志.md` 1 对。
- 待办 / 风险：Awesome 列表 PR 由上游维护者异步审核，合并时间取决于外部维护者排期，收录状态据实跟踪汇报。
<!--/@AGY-->
