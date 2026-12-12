# 项目 C（v1.0）· 干净环境从零复现记录（Clean-Room Reproduction Audit）

> 目标：验证外部读者在**无本机 `~/multi-ai-data`、无预下载 ONNX 模型、无私有语料**的全新原生 WSL 克隆环境中，一条命令跑通 `eval/reproduce.py` 的真实耗时与失败点。

---

## 一、复现环境与性能三元组

| 维度 | 实测规格 |
|---|---|
| **硬件** | `AMD Ryzen 7 8745HS`（12 逻辑核）/ `9.7 GB RAM` / GPU `none` / `WSL2 Linux 6.18.58.1` / `Python 3.14.4` / `Node v24.15.0` |
| **并发** | `concurrency = 1`（顺序执行） |
| **隔离条件** | 全新 `git clone` 至 `/tmp/hb-cleanroom-v10` + 全空 `HOME=/tmp/hb-cleanroom-home-v10`（无 `~/multi-ai-data`、无 ONNX 模型、无 `tokenizer.json`） |
| **输入规模** | 公开夹具 `eval/fixtures/portable_corpus/events.jsonl`（40 事件 + 14 会话 = 54 块）；12 便携任务（22 次三路径调用 + 30 格 × 3 遍 10×3 Spike） |

---

## 二、首轮复现 `v0.8.0-eval` 暴露的 3 类真实失败点与修复

| # | 失败现象（实测于 `v0.8.0-eval`） | 根因 | `v1.0` 修复与验证 |
|---|---|---|---|
| **CR-1（P0 阻塞）** | 原生 WSL 克隆中 `test_v076.py` 3 项超时契约测试失败：`bash: //wsl.localhost/Ubuntu/tmp/.../run-*.sh: No such file or directory`（exit 127） | `mcp/handoff-bridge-mcp.mjs` 的 `winToWsl()` 只转换 `C:\...` 盘符路径，未处理 Windows Node 传入的 `\\wsl.localhost\<distro>\...` / `\\wsl$\<distro>\...` UNC 路径 | 提交 `77e2046` 修复 `winToWsl()` 兼容 UNC 路径；干净原生 WSL 克隆重跑 **49/49 全绿** |
| **CR-2（口径差异）** | 空 `HOME` 下无 `tokenizer.json` 与 ONNX 模型，自动降级为 `EMBEDDING_PROVIDER=hash` + `regex_fallback` 分词，均值 token 从 `1,724` 变为 `1,031`（-40%），耗时快 10× | `LocalTokenCounter` 与 `reproduce.py` 未在汇总头显式打印当前 `Embedding` 与 `Tokenizer` 模式，易被外部读者误判为口径不一致 | 提交 `77e2046` 在 `PORTABLE REPRO SUMMARY` 显式输出 `Elapsed / Embedding / Tokenizer`，并在 README 并列写清 `hash` 与 `onnx` 两套预期输出 |
| **CR-3（依赖提示）** | 裸 `python3 -m venv`（未装依赖、无离线 wheel 缓存）直接跑脚本抛原始 `ModuleNotFoundError` | `eval/reproduce.py` 缺少前置依赖预检 | 提交 `77e2046` 增加 `check_preflight_deps()`，缺包时直接列出缺失模块与 `pip install -r requirements.txt` 命令 |

---

## 三、修复后干净环境二次从零复现实测（`77e2046` / `v1.0`）

```bash
rm -rf /tmp/hb-cleanroom-v10 /tmp/hb-cleanroom-home-v10
mkdir -p /tmp/hb-cleanroom-home-v10
git clone --quiet <repo> /tmp/hb-cleanroom-v10
cd /tmp/hb-cleanroom-v10
HOME=/tmp/hb-cleanroom-home-v10 bash eval/reproduce.sh --mode portable --out-dir /tmp/hb-cleanroom-home-v10/out
```

**实测耗时与结果**：

| 阶段 | 耗时 | 结果 |
|---|---:|---|
| `git clone` | `1.0 s` | 成功 |
| 1/3 单元与契约测试（41 backend + 8 eval） | `13.6 s` | **49 / 49 OK**（含 3 项原生 WSL UNC 超时进程组清理验证） |
| 2/3 便携语料导入（54 块，`hash` 嵌入）+ 三路径 88 次调用 | `~3.2 s` | `small_only` 63.6% (`374 tok`) / `single_heavy` 100% (`1,031 tok`) / `small_first_routing` 100% (`671 tok`, -35.0%) / `cached_routing` 100% (`591 tok`, -42.7%) |
| 3/3 便携 10×3 确定性 Spike（90 次执行） | `~5.6 s` | 确定性 **`30 / 30`（100.0%）**，结论 **`CONTINUE`** |
| **端到端总耗时（含 clone）** | **`23.4 s`**（`reproduce.sh` 本体 **`22.4 s`**） | **exit 0** |
