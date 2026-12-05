# 多AI交接桥 (Multi-AI Handoff Bridge)

> 把 A agent 干过的事，送到 B agent 手里——**跨产品、全本地、零额度、不上传任何数据**。

你同时用 ChatGPT、Codex、Claude、Trae 等多个 AI，它们的会话格式互相隔离，换手时新 AI 不知道旧 AI 干过什么。本桥自动读取各 agent 留在本机的公开会话记录，建一个可检索的证据库；接手方通过 MCP 工具 `get_handoff_brief` 按需生成一份《交接简报》——**每条都带原始日志行号，可回查核对**。

**按需冷启动、跑完即退，无常驻服务；全链路不调用任何 LLM、不联网上传，隐私数据不出本机。**

## 它是什么 / 不是什么（诚实边界）

| 能做（实测） | 不能做 |
|---|---|
| 跨产品采集会话与文件操作证据（redact 掩码） | 不做实时共享记忆（agents 不写共享存储） |
| 增量懒补（行偏移水位线，无新行不耗资源） | 不做任务派发/消息（等 A2A 生态，见 Roadmap） |
| 三路混合检索（向量+关键词+结构化过滤） | 简报无 LLM 综合——**是线索+出处，不是终稿** |
| 交接简报：意图/成果/决策/未完成线头/路径/时间线/待办 | 长线项目历史召回有上限（实测 78.9/100，见验收） |
| 行号回查（控制台/API 可逐条核对原始事件） | 封闭产品（如 ChatGPT 桌面版）需配套事件监控器采集 |

**验收数据**：3 用例回归评测 94.6/100；真实交接场景硬验收：录音记忆项目 100/100、任务提醒项目 78.9/100（答案 key 机械打分、行号扎根原始日志）。全程内存 ~0.5GB 峰值、生成一份简报约 5-8 秒。

## 架构（四个环节，全部可检查）

```
① 采集   ingest/export-corpus.mjs 只读导出各 agent 公开会话（redact 掩码）
            └─ 可选：外部事件监控器的 events.jsonl（增量懒补）
② 归一化  events_to_corpus.py → 语料 JSONL（水位线幂等）
③ 检索   store_light.py：docs.jsonl + emb.npy + numpy 融合（零 torch）
            └─ 嵌入：ONNX（默认 int8，可选 fp32 与 ST 语义逐位一致）
④ 简报   handoff_brief.py → 《交接简报》（分八节，每条带 events.jsonl:行号）
```

存储后端默认 `light`（纯 numpy，~470MB）；保留 `MULTI_AI_STORE=seekdb` 旧路径作对照。

## 快速开始

前提：Windows + WSL2（Ubuntu 等含 python3、node）。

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

注册 MCP 工具 `get_handoff_brief`（参数：`src`=交出方、`dst`=接手方、`topic`=主题关键词、`intent`=接手意图），AI 在接手场景自动调用，无需启动引擎：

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

环境变量：`HB_CATCHUP=0` 关闭简报前增量补录；`MULTI_AI_EVENTS` 指向外部事件流（可选）；`HB_REGISTRY` 指向进程登记中心（可选，未配置则跳过登记）。

## 隐私立场

- 全部计算与数据留在本机；简报管道**不调用任何 LLM、不联网**（嵌入模型本地 ONNX 推理）
- 采集器只读导出 agent 的**公开**会话与文件操作，带 redact 掩码；密钥类内容不入库
- `events.jsonl`、语料、向量库全部落本机数据目录；本仓库不含任何用户数据

## 采集器适配现状

内置：**DeepSeek Harness / WorkBuddy / Codex CLI** 三类本地 agent 会话。其他产品（Claude Code、ChatGPT 桌面版等）需要为它们的私有会话格式写适配器——欢迎 PR；`ingest/lib/session-index.mjs` 是适配器基座。

## Roadmap

- **本地小模型简报**：用本地 LLM（如 Qwen 4B 级）做简报综合，解决无 LLM 管道的条目级筛选上限（红线不破：仍本地、零额度）
- **多产品采集器**：逐步内置更多 agent 的会话适配器
- **A2A 接入**：协议生态成熟后，桥的证据层直接作为 agent 互任务的事实来源

## 版本

- **v0.7.2**（2026-11-12）：内存优化（light 后端，简报全链 1458MB→472MB）；实时性硬验收（时间窗检索 + 识别词会话归属）；MCP 接入 ZCode；本仓库首次公开发布。
- 0.4.x-0.6.x 的演进细节见各 agent 维护记录（检索/简报/插件化/工作台模组化）。

## License

MIT

<!--@GPT 2026-12-04T15:52-->
## v0.7.6：归属隔离与可回溯历史窗口

- ①~④ 与 ⑧ 仅展示交接双方；交出方成果独立标注、配额优先，外部 agent 留在 ⑤。
- 历史项目按最新匹配活动计算末段 14 天窗口；近期项目沿用当前 14 天窗口，元信息记录 UTC 日期区间。
- 生产索引缺少交出方成果时，从已有出处或 `MULTI_AI_EVENTS` 指定的原始事件流只读补召；不触发补录或改写索引。上限 64 MiB / 200,000 行 / 每端 120 项，仍可能截断超大事件流。
- ⑩ 独立补充只读 Git/维护日志证据：`--repo-dir` 可重复、`HB_REPO_DIRS` 按平台路径分隔符配置、MCP 可选 `repo_dirs` 字符串数组。Qoder/Trae 可从已抽取且本地存在的路径自动发现；Windows 路径可在 WSL 映射。`--no-repo-evidence` 或 `HB_REPO_EVIDENCE=0` 禁用。
- 补充层只展示来源，不判断提交或日志是否实现了需求；最多 3 仓库、每仓 120 次提交、3 个日志，每日志最大 128 KiB，超过跳过，Git 单次超时 3 秒。
- MCP 0.7.6 保留原四参数契约；错误 stderr 正确展开，shell EXIT trap 清理临时文件。注册器可选，优先 `HB_REGISTRY`，否则探测同级工具目录。

WSL 环境先读取 `~/handoff-bridge.env`。后端依次探测 `HB_BACKEND_WSL`、`HB_BACKEND_DIR`、`~/handoff-bridge/backend`、`~/hb-backend`、脚本相对 `../backend`；Python 依次探测 `HB_PY_WSL`、`HB_VENV_PY`、`~/handoff-bridge-venv/bin/python`、`~/recallloop-venv/bin/python`、`python3`。启动器按 main.py 校验并在默认安装路径之前优先当前源码 backend，安装脚本继续创建标准 handoff-bridge 虚拟环境。

```sh
cd backend
python -m unittest test_v076.py -v
python run_eval_suite.py
python eval_multi_agent.py --json-out after.json
python eval_multi_agent.py --json-out after.json --baseline before.json --comparison-out comparison.md
```

单元测试使用隔离临时数据，不需要模型；MCP shell 执行契约需要 bash 与 Node（Windows 原生运行会跳过 shell 执行部分，请在 WSL 运行）。真实检索评测需要已导入的数据及本地嵌入模型。MCP 日常默认仍启用 catchup；只读评测与生产库审计应设置 `HB_CATCHUP=0`。
〔GPT·12-04 15:52〕
<!--/@GPT-->

<!--@GPT 2026-12-04T16:01-->
### v0.7.6 复核修订

第⑩节按 topic 关键词匹配，只输出每仓最多8条提交与8条日志，总计最多24条；显式仓库零关键词命中时至多展示3条最近提交并注明未命中主题。自动发现仓库零命中时不输出。②成果按归属合并，每组标题只出现一次；未指定交接端时不强行分组。MCP候选路径安全展开 `$HOME/` 和 `~/` 前缀，不使用 eval。新增回归后共9项单测通过，原三例均分94.6不变。
〔GPT·12-04 16:01〕
<!--/@GPT-->

<!--@GPT 2026-12-04T16:13-->
### 独立评审后修订

16项测试通过，原三例100.0/94.3/93.3、均分95.9；补齐未来事件全局过滤、最新时间线配额、坏事件/超长行容错、安全日志读取、有界git流读取、进程组超时TERM/KILL确认退出、serve入口探测和结构化评测计数。真实1200ms父子超时清理测试与正常MCP调用均通过；四端详细采样见使用效果及VALIDATION。
〔GPT·12-04 16:13〕
<!--/@GPT-->

<!--@GPT 2026-12-04T16:23-->
### R2 两项边界收口

时间戳统一以本次简报生成时刻为上界，原始事件补召共享同一时刻；拒绝所有未来事件（无一天宽限），索引at=0兼容保留。新增一小时后高分成果测试同时覆盖索引与原始事件补召。

整个启动器运行在 `setsid --wait` 独立进程组内，由组内启动器第一时间原子发布自身PGID；超时清理先原子发布cancel标记，再等PGID最多约3秒。执行Python前再次检查cancel，已发布PGID则TERM/KILL并确认组内无运行成员后才移除临时文件与注销登记；PGID一直未发布则明确返回清理未确认并保留cancel及登记，不能把缺少PID文件当作已退出。正常退出也保留PGID发布直到Node接到宿主关闭，避免正常退出与超时清理争抢元信息。

18项单测全绿：1200ms常规超时验证父子进程终止；PGID发布前插入2秒延迟的真实Node端到端测试验证cancel阻止Python启动、启动器组已终止、零临时残留。原三例100.0/94.3/93.3，均分95.9；四端成果归属100%、外部误召0%，Qoder/Trae补充各8条。完整性能表以本次重新采样为准，正常MCP调用另行实测。

〔GPT·12-04 16:23〕
<!--/@GPT-->
