# PRODUCT.md · 项目 C「Agent 产品化」

> 仓库：`multi-ai-handoff-bridge`
> 本文件是项目 C 的产品化主文档：现状审计、真实数据源、产品化缺口、里程碑与指标口径。
> 最近更新：2026-12-11（里程碑 M1）
> 当前基线提交：`1130b2c`（M1 改动见本文件第 8 节）

---

## 0. 一句话定位

把本机已有的 **AI 会话日志、Git 仓库、Markdown 文档**变成一组可被任意 MCP 客户端调用的工具；每次任务有台账、可回放、可度量，而不是一次性演示脚本。

**判定“不是 demo”的六条硬标准**（本项目按此验收，不按功能列表自嗨）：

1. 接的是真实数据源，不是仓库里的合成样例。
2. 工具有稳定的输入/输出 schema、结构化错误、超时与重试。
3. 多步任务有状态机/任务图，失败能定位到具体步骤。
4. 检索是混合检索 + 重排，不是单路向量或关键词。
5. 每次调用写使用日志，失败案例能回流成回归用例。
6. 一条命令可安装/自检，指标全部能从真实日志重算。

---

## 1. 现状审计（2026-12-11 实测）

### 1.1 已验证可运行的能力

| 环节 | 实现 | 本轮实测 | 边界 |
|---|---|---|---|
| 采集 | `ingest/export-corpus.mjs` + `ingest/lib/session-index.mjs` | 本机发现 **147 个会话**：WorkBuddy 30、Codex 61、DeepSeek Harness 56；近 14 天 79 个 | 仅内置 3 家适配器；Claude Code / OpenCode / ZCode 尚未接入 |
| 归一化 | JSONL 语料 + 行偏移水位线，幂等增量 | 2 个 Codex 会话导出 140 条可检索块（message 104 / change 34 / session 2） | 文件变更块在真实生产库中偏少（见 1.3） |
| 检索 | `store_light.py`：ONNX 384 维向量 + 关键词 + owner/kind/sessionId 过滤，numpy 全量融合 | 隔离库导入 `written=140`、`collectionCount=140`，三条示例查询均返回带 `srcFile:srcLine` 的结果 | 权重固定 `KEYWORD_WEIGHT=0.4`；无重排/去冗余 |
| 简报 | `handoff_brief.py`：①~⑩ 节，机械汇总 + 行号引用 | 140 条小库生成 1,504 bytes 简报；生产库 MCP 调用生成 27,743 bytes 简报 | 不做 LLM 综合；长线召回有上限 |
| MCP | `mcp/handoff-bridge-mcp.mjs`，手写 JSON-RPC stdio | `initialize` 0.7.6 → `tools/list` 1 个工具 → `tools/call` 成功；冷启动 **19,700 ms**，`isError=false`，台账 `ok=true` | 只有 `get_handoff_brief` 一个工具；无进度通知 |
| 控制台/API | FastAPI + 静态页，Bearer + loopback 校验 | 安全契约 **22 项**全过；普通契约 **19 项**全过 | 控制台是人工检查面，不是产品主入口 |
| Git 证据 | `repo_evidence.py`，只读 `git log` + DEVLOG/维护日志 | 单次最多 3 个仓、120 条提交、3 个日志文件、128 KiB/文件、输出 24 行 | 只能作为简报第 ⑩ 节，未成为独立工具 |
| 多步派工 | `dispatch.py`：选目标 → 检索 → 四判据质检 → 换策略重捞（最多 2 轮）→ 交叉核验 → 整合 | 代码与 `/api/dispatch` 存在；未通过 MCP 暴露 | 依赖 PowerContext 做最终交接；不是通用任务图 |

### 1.2 本轮跑通与修复

| 项目 | 修复前 | 修复后 |
|---|---|---|
| `test_v076.py` | 19 项中 1 项 ERROR：`serve-bridge.sh` 在 Windows 克隆后是 CRLF，WSL bash 报 `syntax error near $'\r'` | **19/19 OK**（18.379 s） |
| `test_security.py` | — | **22/22 OK**（2.264 s） |
| `importer.py --sample` | 导入成功后打印 `log['wherePushdown']` 触发 `KeyError`（light 后端的 full-hybrid 日志没有该字段） | 改为 `.get(..., 'n/a')`，示例检索正常输出 |
| 换行符 | 仓库无 `.gitattributes`，`core.autocrlf=true` 会把所有 `.sh` 写成 CRLF | 新增 `.gitattributes`，`.sh/.mjs/.py/.md` 强制 LF，`.cmd/.bat` 保持 CRLF |

### 1.3 生产索引快照（本机真实数据，不是样例）

`~/multi-ai-data/light`：

- 文档总数 **3,963**
- 按类型：message **3,803**、session **157**、change **3**
- 按 owner：workbuddy 1,299、chatgpt 1,162、zcode 498、deepseek 471、trae 367、qoder 144、david 12、muse 10

**这张表暴露两个真实问题**：

1. `change` 只有 3 条。当前 user 真正需要的“改了哪些文件/哪次提交”主要不在会话语料里，必须补 Git 数据源。
2. 生产库的 owner 与当前适配器发现的 owner 不是同一批（生产库含 chatgpt/qoder/trae 等历史事件流）。说明采集链路存在“事件流”和“会话直读”两套来源，产品化时要统一口径。

### 1.4 基准数字的诚实说明

README 里的 `95.9/100` 是 **v0.7.6 历史合成样例结果**。`backend/eval_brief.py` 开头已注明：用例是虚构的 window/process/media 项目，且 `run_eval_suite.py` 需要配套的合成 events 语料，而该语料不在仓库里。**本轮没有重跑，也不会把它当作当前产品指标。**

本轮可复现的只有：41/41 单测通过、3,963 条真实索引、MCP 冷启动 19.7 s。完整命令与原始输出见 `docs/audit-2026-12-11.md`。

---

## 2. 可接入的真实数据源（本轮锁定 3 个）

### 数据源 A：本机 AI Agent 会话日志（最高价值）

| 项 | 内容 |
|---|---|
| 已有适配 | DeepSeek Harness（`.dsh/sessions/*.jsonl.zstd`）、WorkBuddy（`.workbuddy/projects/*.jsonl` + `workbuddy.db`）、Codex（`.codex/state_5.sqlite` + rollout JSONL） |
| 本轮发现 | 已支持 147 个会话；未支持：Claude Code **67 个 JSONL**（149 个项目目录）、OpenCode **374 个会话 / 13,997 条消息 / 24,520 个 part**（`opencode.db`）、ZCode **3,496 个 JSON/JSONL 文件** |
| 读取方式 | 只读；DB 用 `readOnly` 打开；大文件有 64 MiB / 200k 行预算；文本先 redact 再入语料 |
| 可封装工具 | `search_sessions(query, owner?, since?, top_k?)`、`get_session(session_key)`；返回 `text + citation{srcFile,srcLine} + owner + sessionKey` |
| 产品价值 | 直接回答“A agent 上次做到哪、为什么改、还欠什么”；是交接桥的根基 |
| 风险 | 各家格式差异大；DB 可能被占用；日志会滚动/删除；隐私必须本地 redact |

### 数据源 B：本机 Git 仓库（最硬的“真实产出”）

| 项 | 内容 |
|---|---|
| 本轮发现 | `~/repos` 下 **32 个 Git 仓库、2,696 条提交**（不含 worktree 与其它目录） |
| 已有能力 | `repo_evidence.py` 已只读读取 `git log`、`DEVLOG.md`、`维护日志*.md`，按 topic 过滤，最多 24 行 |
| 读取方式 | `git --no-pager -C <repo> log/show/status/diff --stat`；禁网络、禁写、禁 hooks；3 s / 128 KiB 预算 |
| 可封装工具 | `git_context(repo, topic?, since?, limit?)`；返回提交、变更文件、diffstat、工作区状态，每条带 `repo:sha` 引用 |
| 产品价值 | 补上生产语料里只有 3 条 `change` 的短板；面试追问“改了哪些文件”时能直接给证据 |
| 风险 | 大仓/二进制 diff 体积；路径逃逸；`git` 不在 PATH；只读边界必须测试 |

### 数据源 C：本机 Markdown 文档库（最容易被忽略的“决策上下文”）

| 项 | 内容 |
|---|---|
| 本轮发现 | 本机 Obsidian vault **3,053 篇 `.md`**；仓库内 README/DEVLOG/VALIDATION 等文档另计 |
| 读取方式 | 只读遍历，跳过 `.git/node_modules/.venv`；按标题层级切块（约 600–900 字），记录 `path:startLine-endLine`；不索引二进制 |
| 可封装工具 | `search_docs(query, root?, top_k?)`；返回标题路径、片段、`path:line` 引用 |
| 产品价值 | 把“为什么这么定”“踩过什么坑”从笔记里捞出来，补会话日志说不清的决策背景 |
| 风险 | vault 路径可能含中文/空格；笔记有隐私；切块质量直接影响引用准确率 |

> 本轮实际跑通的是 A（采集 + 检索）和 B（简报第 ⑩ 节的只读 Git 证据）。C 只做了盘点，**尚未接入**，因此不计入“已完成能力”。

---

## 3. 产品化缺口（按优先级）

| ID | 缺口 | 证据 | 严重度 | 归属里程碑 |
|---|---|---|---|---|
| G1 | MCP 只有 1 个工具，数据源 B/C 不能独立调用 | `tools/list` 仅 `get_handoff_brief` | P0 | M2 |
| G2 | Claude Code / OpenCode / ZCode 真实日志未接入 | 67 个 JSONL、374 个会话、3,496 个文件均不可检索 | P0 | M2/M4 |
| G3 | 多步编排只在后端 API，未暴露为 MCP；无持久化任务状态 | `dispatch.py` 存在，`/api/dispatch` 不是 MCP 工具 | P0 | M3 |
| G4 | 无重排/去冗余，权重固定；无真实查询金标 | `KEYWORD_WEIGHT=0.4` 写死；无 Recall 评测 | P1 | M4 |
| G5 | 台账字段不足，无法直接算四项指标 | ledger 只有 ts/ok/duration/bytes，没有 citation 数、步骤耗时、首内容时间、task_id | P0 | M3 |
| G6 | 安装不是“一条命令” | 需 Windows + WSL2 + Python + Node + 112 MB 模型；本机 WSL 内无 `node`，采集实际跑在 Windows Node | P0 | M2 |
| G7 | 失败案例无回流队列/回放 | 失败只写 error 字符串，没有 fixture 与 replay | P1 | M4 |
| G8 | 引用没有自动校验 | 简报引用只在人工控制台可点开；无批量 verifier | P0 | M4 |
| G9 | 评测不可从干净仓库复跑 | `eval_brief.py` 需的合成 events 不在仓库；README 95.9 无法重算 | P1 | M4 |
| G10 | MCP 默认把简报写进仓库 `mcp/tmp/briefs` | 本轮 MCP 调用 `brief_path` 落在 repo 内 | P1 | M2 |
| G11 | 无版本化工具 schema / 统一错误码 | 现在只有 `isError` + 文本 | P1 | M2 |
| G12 | 控制台单任务串行、启动依赖多 | `brief_run` 同时只允许 1 个任务 | P2 | M3 |

---

## 4. 里程碑计划

> 原则：每个里程碑都要有“可复现的验收命令 + 真实日志证据”，没有数字就不写数字。

### M1 · 审计与产品定义（2026-12-11，已完成）

**交付**
- 跑通现有测试与端到端链路；修复 CRLF 与 `importer --sample` 两个真实缺陷。
- 盘点 3 个真实数据源（A/B/C）并给出可接入方式。
- 本文件 `PRODUCT.md` + `docs/audit-2026-12-11.md`。
- README 增加产品化状态与基准口径说明。
- commit。

**验收**
- `python -m unittest test_v076.py` 19/19、`test_security.py` 22/22。
- 隔离库导入 140 条、检索有引用、简报可生成。
- MCP `initialize → tools/list → tools/call` 成功，台账 `ok=true`。

### M2 · MCP 数据源工具 + 一键安装（2026-12-12 ~ 12-14）

**要做**
1. 把 MCP 从“单工具壳”改成工具注册表，新增：
   - `search_sessions`（数据源 A）
   - `git_context`（数据源 B）
   - `search_docs`（数据源 C，先支持显式 `root`，不做全盘扫描）
2. 统一错误契约：
   ```json
   { "code": "SOURCE_UNAVAILABLE|INVALID_ARGUMENT|TIMEOUT|NOT_FOUND|PERMISSION_DENIED|INTERNAL",
     "message": "...", "retryable": true, "hint": "..." }
   ```
3. 简报落盘改到 `MULTI_AI_DATA_DIR/briefs/`，不再写仓库。
4. 一键安装：
   - Windows：`install.ps1`（检测 WSL2/Node/Python → 建 venv → 装依赖 → 下模型 → 自检 → 打印 MCP 配置）。
   - WSL：`install.sh` 保持，但增加 `node` 检测与明确报错。
   - `doctor` 子命令：逐项检查 backend/venv/model/index/MCP 配置。
5. 故障注入测试：缺语料、坏 repo、超时、无写权限、非法参数。

**验收**
- `tools/list` 返回 4 个工具；4 个工具各至少 1 次真实调用成功。
- 6 类错误码各触发 1 次，客户端收到结构化错误，不崩溃。
- 从干净克隆按 README 一条命令完成安装；`doctor` 全绿。
- 20 次故障注入 0 未捕获异常。

### M3 · 多步编排 + 使用日志 + 指标 CLI（2026-12-15 ~ 12-17）

**要做**
1. 新增 MCP 工具 `run_handoff_task`，任务图固定为：
   `resolve_sources → search_sessions → git_context → search_docs → rank/dedup → build_brief → verify_citations → write_run_log`
2. 每步：超时、最多 2 次重试、指数退避、幂等键；失败写 `failed_step`，后续步骤按策略降级（例如 Git 不可用仍出会话简报）。
3. 新增 `run-log.jsonl`，每次任务一行，字段至少：
   `task_id, started_at, steps[{name,ms,ok,attempts,error_code}], citations_total, citations_verified, first_content_ms, result_bytes, status, failure_class`
4. `backend/metrics.py`：从 ledger + run-log 聚合，输出样本量、成功率、引用准确率、首内容 P50/P95、失败类型分布。
5. 真实跑 20 个本机交接任务（选真实项目，不造数据）。

**验收**
- 20 个任务全部有 run-log；指标 CLI 能重算出同一组数字。
- 任一必选步骤失败时，任务返回结构化失败，不允许“静默空简报”。
- 首内容时间与总耗时分开统计；冷/热启动分开标记。

### M4 · 混合检索重排 + 引用校验 + 失败回流（2026-12-18 ~ 12-20）

**要做**
1. 检索加一路 BM25/RRF 融合，向量/关键词/BM25 三路分数归一后融合；候选集加 MMR 去冗余。
2. 可选本地重排：规则重排（标题/路径/时间/来源权威）优先，不引入 LLM；如后续引入本地小模型，必须单独开关并记录成本。
3. `citation_verify.py`：对每条引用打开 `srcFile:srcLine`，校验行存在、关键实体/路径 token 命中；输出 `verified/total` 与失败明细。
4. 从失败案例建 30 条真实查询金标（问题 + 期望引用行），跑 Recall@5、引用准确率、噪声率；失败进 `tests/fixtures/failures/`，每次回归重放。
5. 补 Claude Code / OpenCode 适配器（至少一个），用真实日志验证。

**验收**
- 30 条金标可一键重跑，报告含样本量与计算脚本。
- 引用准确率有分子/分母与失败样本，不接受只报百分比。
- 改动前后同一金标对比；若无提升，如实写“无提升”。

### M5 · 打包、自动注册与对外报告（2026-12-21 ~ 12-22）

**要做**
1. 生成 Codex / Claude Code / OpenCode / Trae 的 MCP 配置片段，`install` 可选自动写入（写前备份）。
2. `doctor` + 版本号 + 升级/卸载说明。
3. 指标报告：任务成功率、引用准确率、首内容 P95、人工耗时对比，全部带日志路径与样本量。
4. README 更新为“可安装产品”叙事，保留诚实边界。

**验收**
- 在一台未装过的环境（或干净用户目录）完成安装到首次成功调用。
- 报告里每个数字都能点回原始日志行。
- 无编造指标；未测量的项明确写“未测量”。

---

## 5. 指标口径（先定义，再测量）

### 5.1 任务成功率

- 统计对象：`run_handoff_task` 的每次真实调用（`run-log.jsonl`）。
- 机器成功：`status=ok` 且 `citations_verified / citations_total >= 0.9` 且简报包含“接手意图 + 至少 2 个证据节”。
- 人工成功：接手方对简报可用性打分 ≥4/5（单独记录，不混入机器成功率）。
- 报告必须同时给：成功数 / 总数、失败类型分布。

### 5.2 引用准确率

- 每次任务随机抽 `min(20, citations_total)` 条引用（不足全查）。
- 校验：`srcFile` 存在、`srcLine` 在文件范围内、该行文本包含简报声明的关键实体/路径 token 中至少 1 个。
- `citation_accuracy = verified / sampled`；报告附分母、抽样方法、失败样本路径。
- 这是“引用可回查率”，不是“答案语义正确率”，两者分开写。

### 5.3 首 token / 首内容 P95

- 起点：MCP 收到 `tools/call` 的时刻。
- 终点：第一个 `notifications/progress`（或第一个 content 块）到达客户端的时刻。
- 样本：至少 20 次真实调用；冷启动（worker 新起）与热启动（复用进程）分开统计。
- 同时记录总耗时，避免把“首内容快、整体很慢”藏起来。

### 5.4 人工耗时对比

- 10 个真实交接任务，同一操作者、同一项目、同一信息范围。
- `T_manual`：从零手写一份等效交接说明的耗时。
- `T_tool`：调用工具 + 阅读/核对简报的耗时。
- 记录起止时间戳与任务 ID；报告 `(T_manual - T_tool) / T_manual`，并注明是否含等待模型冷启动。
- 没有配对样本就写“未测量”，不用估计值代替。

---

## 6. 数据与证据规则

1. **所有数字必须能回到日志**：`mcp/call-ledger.jsonl`、`retrieval_log.jsonl`、`dispatch_log.jsonl`、未来 `run-log.jsonl`。
2. **合成数据只用于单测**，不得进入产品指标；合成结果必须标 `synthetic`。
3. **不跨仓库写入**：对其它仓库只读（git log/show/status），不建索引、不改文件、不跑 hooks。
4. **隐私**：会话文本先 redact；文档索引只落本机数据目录；报告不贴真实会话原文。
5. **可复现**：每个指标报告附命令、日期、样本量、代码提交号。

---

## 7. 风险与边界

| 风险 | 影响 | 处理 |
|---|---|---|
| Windows + WSL2 双环境 | 安装/路径/换行符问题 | `.gitattributes` 固定 LF；M2 做 `doctor` 与一键安装 |
| Node 只在 Windows、Python 只在 WSL | 采集与后端跨边界 | 明确分工：采集用 Windows Node，检索/简报用 WSL Python；安装脚本检测 |
| 会话日志格式会变 | 适配器失效 | 适配器单测 + 失败样本；M4 补 Claude/OpenCode |
| 大日志/大仓库 | 内存与超时 | 已有 64 MiB/200k 行、128 KiB/3 s 预算；M3 每步超时 |
| 引用看似有、实际错行 | 指标虚高 | M4 上 citation verifier；报告分子/分母 |
| 真实用户数据进仓库 | 隐私事故 | 真实语料只在本机数据目录；报告只写计数与路径类别 |
| 历史 95.9 被误读为当前 | 对外失真 | README/本文件明确标历史合成；不再引用为当前指标 |

---

## 8. 本次改动（M1）

| 文件 | 改动 |
|---|---|
| `.gitattributes` | 新增；`.sh/.mjs/.py/.md` 强制 LF，`.cmd/.bat` 保持 CRLF，避免 Windows 克隆后 WSL 脚本报 `\r` 语法错误 |
| `backend/importer.py` | `--sample` 日志字段改用 `.get('wherePushdown', 'n/a')`，修复 light 后端下的 `KeyError` |
| `PRODUCT.md` | 本文件 |
| `docs/audit-2026-12-11.md` | 审计命令、原始结果、修复前后对照 |
| `README.md` / `README.zh-CN.md` | 增加产品化状态、41/41 测试与基准口径说明 |
| `DEVLOG.md` | 记录本次审计与改动 |

**验证命令（WSL）**

```bash
cd backend
python -m unittest test_v076.py -v      # 19/19 OK
python -m unittest test_security.py     # 22/22 OK
```

**端到端（隔离数据目录）**

```bash
MULTI_AI_DATA_DIR=/tmp/hb-audit-data \
MULTI_AI_ONNX_DIR=$HOME/multi-ai-data/onnx \
python importer.py --corpus /path/to/corpus.jsonl --sample
```

---

## 9. 下一步（M2 开工顺序）

1. 抽 `mcp/handoff-bridge-mcp.mjs` 的工具注册与 worker 调用层，避免每个工具复制一套进程管理。
2. 先做 `git_context`（只读、边界最清楚），再做 `search_sessions`，最后 `search_docs`。
3. 同步定义错误码与 `doctor`，安装脚本最后收口。
4. 每完成一个工具，补一条真实调用台账 + 一条故障注入用例。
5. M2 结束再更新本文件与 README，不提前写“已完成”。
