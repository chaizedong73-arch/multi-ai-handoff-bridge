# 验证样例：多AI交接桥（Qoder 赛题）

提交材料要求「验证样例：初始数据 + 输入 + 步骤 + 预期结果」，并展示 seekdb / PowerContext 真实发挥作用。本文件即验证样例正文；第 5 节执行记录表在阶段 5 由实际运行结果回填。

## 1. 初始数据

| 文件 | 内容 | 用途 |
| --- | --- | --- |
| `demo-data/sample-corpus.jsonl` | 合成演示语料 12 条（2 个会话、8 条消息、2 条文件操作；虚构项目「校园二手书交易小程序」，数据均不含真实个人信息） | 主验证语料 |
| 用户本机 agent 会话（可选） | 运行 `node ingest/export-corpus.mjs` 从本机 DeepSeek Harness / WorkBuddy / Codex CLI 公开会话导出 | 真实语料扩展 |

## 2. 环境准备（见 README 快速开始）

```bash
bash install.sh                      # venv + 依赖 + 嵌入模型(int8) + 自检
```

## 3. 验证步骤与预期结果

### V1 语料导入 + 检索库建立（seekdb 模式合规演示）

- **输入**：`backend/demo-data/sample-corpus.jsonl`。
- **步骤**：
  ```bash
  "$HOME/handoff-bridge-venv/bin/python" backend/importer.py --corpus demo-data/sample-corpus.jsonl
  ```
- **预期**：返回 `written=12`、`collectionCount=12`、`byKind={message:7, change:3, session:2}`（2026-11-12 实测值）。
- **seekdb 合规跑法**：默认后端为 `light`（零 torch、~470MB 峰值）；设置 `MULTI_AI_STORE=seekdb` 可切换 pyseekdb 嵌入式三路混合检索（HNSW cosine），验证 seekdb 实际参与检索链路。
- **PowerContext 合规跑法**：`backend/dispatch.py` / `backend/pc.py` 走 PowerContext 本地 Server 的 `/v1/memory/*`、`/v1/context/prepare` 端点做跨会话记忆与上下文准备（`POWERCONTEXT_URL` 指向本地 `powercontext server run`）。

### V2 三路混合检索（带出处）

- **输入**：查询「支付 模块」。
- **步骤**：`backend/handoff_brief.py` 内部 `store.hybrid_search`；或启动控制台（`start-bridge.cmd` → http://localhost:8765 ）在检索页查询。
- **预期**：返回 top 结果命中 `demo-s2` 的支付评估消息与 `demo-s1` 的「尚未完成：支付模块还没有接」，每条带 `srcFile:srcLine`（demo-events.jsonl:4 / :9）。

### V3 交接简报（核心功能）

- **输入**：
  ```bash
  "$HOME/handoff-bridge-venv/bin/python" backend/handoff_brief.py \
    --intent "agentB 接手 agentA 的校园二手书交易小程序" \
    --topic "二手书 交易小程序 校园" \
    --src agentA --dst agentB --out /tmp/demo-brief.md
  ```
- **预期**：八节简报——①接手意图（命中 demo-s2 started）②已完成工作（18 项测试/冒烟 5 项）③关键决策（本地存储不上云）④未解决线头（支付沙箱待验证、消息通知未实现——从成功汇报里机械挖出）⑤跨 agent 痕迹（双方）⑥关键路径（demo/src/pay.js 等）⑦相关会话 ⑧时间线；**每条带 demo-events.jsonl 行号**，控制台 `/api/bridge/events/inspect?start=9&limit=1` 可回查原文。
- **验收基线**：本项目按同方法建答案 key 做过硬验收（录音记忆场景 100/100、任务提醒场景 78.9/100），评测套件 3 用例 94.6/100（`backend/run_eval_suite.py` 可复跑）。

### V4 MCP 跨 AI 调用（接手方免启动）

- **输入**：任一 MCP 客户端注册 `get_handoff_brief`（README「MCP 接入」），调用 `{src:"agentA", dst:"agentB", topic:"二手书 交易小程序 校园", intent:"agentB 接手校园二手书小程序"}`。
- **步骤**：客户端发起 tools/call；轻壳 spawn 冷启动 worker（`tools/list` 先行验证）。
- **预期**：约 10-20 秒返回完整简报（首次含模型加载）；调用台账 +1；worker 退出即注销、无残留进程。

### V5 PowerContext 记忆复用（记忆保存 → 后续复用闭环）

- **前置**：安装 `powercontext[cli,server]==1.2.0`（如 `uv tool install --force "powercontext[cli,server]==1.2.0"`；本机验证环境 `~/recallloop-venv` 已自带 1.2.0），然后：
  ```bash
  powercontext server run --host 127.0.0.1 --port 8000 --no-env-file   # 约 6 秒就绪
  ```
- **步骤**：同一 topic 连续生成两次简报（V3 命令跑两遍；`POWERCONTEXT_URL` 默认 `http://127.0.0.1:8000`）。
- **预期**：第一次输出 `[pc] PowerContext 已记录：entry=... artifact=...`（memory/remember + handoff 工件 upsert）；第二次输出 `[pc] 历史交接记忆命中 N 条` 且简报头部出现「**历史交接记忆**：PowerContext 命中…」——上次交接的记录在本次接手中真实复用；PowerContext 端可查到该记忆条目与 handoff 工件。
- **降级**：PowerContext Server 不可达时钩子静默跳过、简报照常生成，不阻塞其余用例。
- **验证状态（2026-11-12）**：**真实 Server 1.2.0 端到端双轮通过**——第 1 次 `entry=mem_ent_6cb2… artifact=handoff`；第 2 次命中 4 条历史记忆、简报第 9 行展示上次交接摘要（3247 bytes）。真实 Server 还暴露并修复了两处 mock 测不出的契约 bug：① `create_handoff` 的 `state[*]` 须为 `{text, citations}` 且 citations ≥1（原传 `summary`/空列表 → 422）；② 同文本重复 `remember` 被服务端去重、返回空 citation（记忆文本加时间戳解决）。详见 `demo-data/validation/`。

## 4. 性能与隐私事实

- 简报全链内存峰值 ~0.5GB（原 pyseekdb+torch 路线 ~1.4GB，-68%）；生成一份简报 5-8 秒。
- 全链路不调用 LLM、不上传数据；采集带 redact 掩码；检索库落本机数据目录。

## 5. 执行记录（2026-11-12 实际运行回填）

环境：WSL2 / `~/recallloop-venv` / 隔离数据目录（不触碰生产库）。完整输出与产物见 `demo-data/validation/`。

| 用例 | 运行时间 | 结果 | 证据（仓库内路径） |
| --- | --- | --- | --- |
| V1 导入（light） | 2026-11-12 02:34 UTC+8 | ✅ `written=12`、`collectionCount=12`、`byKind={message:7,change:3,session:2}` | `demo-data/validation/validation-run-log.txt` §V1 |
| V2 检索（light） | 同上 | ✅ 命中 2 条：`demo-events.jsonl:9`(0.6484) / `:4`(0.5195)，带 srcFile:srcLine | 同上 §V2 |
| V3 简报（light） | 同上 | ✅ 2425 bytes、4 处行号引用（:8/:2/:9/:4） | `demo-data/validation/demo-brief-light.md` |
| V4 MCP | 同上 | ✅ initialize/tools/list 通过；tools/call 1.2s、2986 bytes、8 处行号引用；台账 ok=true | `demo-data/validation/v4-call-ledger.jsonl` |
| seekdb 模式 | 同上 | ✅ 真实 pyseekdb+ST：`written=12`；简报同 2425 bytes/4 引用；检索命中 2 条 | `demo-brief-seekdb.md` |
| PowerContext（真实 Server 1.2.0） | 同上 | ✅ 双轮：第 1 次 `[pc] PowerContext 已记录 entry=… artifact=handoff`；第 2 次「历史交接记忆命中 4 条」且简报头部展示 | `demo-brief-powercontext-run1.md` / `-run2.md` |

回归评测（改动后重跑）：3 用例 **94.6/100**（window 100 / proc 90.6 / media 93.3），与改动前一致。

<!--@GPT 2026-12-04T15:52-->
## V6 · v0.7.6 验证（2026-12-04）

| 回归用例 | v0.7.5 | v0.7.6 |
|---|---:|---:|
| window | 100.0 | 100.0 |
| proc | 90.6 | 94.3 |
| media | 93.3 | 93.3 |
| 平均 | 94.6 | 95.9 |

`python -m unittest test_v076.py -v`：9 项通过，覆盖多端隔离/配额、历史窗口与未来时间戳、归属去重、索引缺失时只读原始事件补召、Git/日志与大小限制、⑩ 契约隔离、真实生成 shell 的 stderr/失败清理及 Python 回退。

独立 Windows Node stdio 客户端实跑运行态 MCP：initialize 版本 0.7.6 → tools/list → zcode 到 antigravity 的 tools/call；ok=true，② 有 zcode finished，调用台账 ok=true，注册/注销完成，完成后 /tmp/hb-mcp-* 为零。设置 HB_CATCHUP=0，未更新生产索引。源码与运行态 SHA-256 一致，既有备份及同步前备份均存在。

四端实测核心区第三方误召均为 0%，② 的交出方占比均为 100%。这个占比是输出归属纯度，不代表成果查全率或语义相关准确率；既有 proc 漏项、media 噪声仍未消除。历史命中采用②/③中早于固定截止日的引用次数，不是金标 Recall。仓库日志为原始证据，不能视作已验收功能。

未覆盖：超上限事件/日志、异常宿主强杀或断电、所有安装环境组合、完整语义金标 Recall、多平台 GUI；PowerContext 实际 Server 复用不在本轮回归范围。
〔GPT·12-04 15:52〕
<!--/@GPT-->

<!--@GPT 2026-12-04T16:01-->
### V6 复核返工验收

原三例仍为100.0 / 90.6 / 93.3，平均94.6；9/9单测通过。新增验证：三仓混合相关/无关提交与日志，只输出相关证据且总量≤24，零命中显式仓库仅最近提交兜底；成果分组标题单次与dst缺省无None；真实生成shell在Python仅 `$HOME/python-link`、后端仅 `~/custom-backend` 可用时仍正确运行。Qoder/Trae真实仓库证据各8条。运行态MCP再次initialize→tools/list→tools/call成功，zcode成果可见、台账ok=true、临时文件零残留；两份备份不变。
〔GPT·12-04 16:01〕
<!--/@GPT-->

<!--@GPT 2026-12-04T16:13-->
### 独立评审后修订验证

- 时间线先取最新20条再升序显示；新增25事件测试确认保留第6~25条。公共候选排除所有晚于本次生成时刻的未来事件，保留at=0合法条目。
- 原始事件补召跳过非对象JSON、坏类型字段、超过1MiB的物理行，继续后续记录且物理行号准确；仍受64MiB读取预算约束，所有端达120项即停止。
- 维护日志打开前lstat拒绝链接、FIFO及其他特殊文件，验证仓内路径与128KiB限额；POSIX无跟随/非阻塞打开后fstat复核inode、类型、大小。git log流式读取最多128KiB、3秒超时并回收进程。
- MCP以setsid创建独立进程组；超时先TERM、最多约1秒等待，再KILL并再次确认无运行成员，才删临时文件和结束WSL宿主；无法确认则明确报错并保留登记。真实1200ms短超时测试含父子进程都忽略TERM，验证KILL升级、父子终止与零临时残留。僵尸表示已退出，不能执行或写盘，由宿主/init回收。
- serve以main.py探测后端，优先显式环境、当前源码backend、标准安装与兼容路径，安全展开HOME/波浪线前缀；与MCP脚本入口探测职责不同。
- 评测只统计结构化出处和第⑩节git/log证据行，正文中的伪owner/伪证据不计数。
- 16项单测全绿；window100.0、proc94.3、media93.3，平均95.9（Before94.6）；四端成果归属100%、外部误召0%，Qoder/Trae仓库证据各8条。
- 时间线不再承担古老事实保底；历史成果名额从20调为30，独立保留历史事实，避免最新时间线取代旧里程碑。未覆盖边界仍包括全量语义Recall、断电/宿主意外强杀及所有部署组合；本轮正常MCP真实调用成功。

〔GPT·12-04 16:13〕
<!--/@GPT-->

<!--@GPT 2026-12-04T16:23-->
### R2 两项边界收口

时间戳统一以本次简报生成时刻为上界，原始事件补召共享同一时刻；拒绝所有未来事件（无一天宽限），索引at=0兼容保留。新增一小时后高分成果测试同时覆盖索引与原始事件补召。

整个启动器运行在 `setsid --wait` 独立进程组内，由组内启动器第一时间原子发布自身PGID；超时清理先原子发布cancel标记，再等PGID最多约3秒。执行Python前再次检查cancel，已发布PGID则TERM/KILL并确认组内无运行成员后才移除临时文件与注销登记；PGID一直未发布则明确返回清理未确认并保留cancel及登记，不能把缺少PID文件当作已退出。正常退出也保留PGID发布直到Node接到宿主关闭，避免正常退出与超时清理争抢元信息。

18项单测全绿：1200ms常规超时验证父子进程终止；PGID发布前插入2秒延迟的真实Node端到端测试验证cancel阻止Python启动、启动器组已终止、零临时残留。原三例100.0/94.3/93.3，均分95.9；四端成果归属100%、外部误召0%，Qoder/Trae补充各8条。完整性能表以本次重新采样为准，正常MCP调用另行实测。

〔GPT·12-04 16:23〕
<!--/@GPT-->
