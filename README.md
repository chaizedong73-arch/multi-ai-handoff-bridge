# Multi-AI Handoff Bridge

<p align="left">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="left">
  <img src="https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square" alt="MIT License" />
  <img src="https://img.shields.io/badge/MCP-stdio-0ea5e9?style=flat-square" alt="MCP stdio" />
  <img src="https://img.shields.io/badge/LLM_Calls-0_(All--Local)-10b981?style=flat-square" alt="Zero LLM Calls" />
  <img src="https://img.shields.io/badge/Peak_RAM-~0.5_GB-6366f1?style=flat-square" alt="Peak RAM ~0.5 GB" />
  <img src="https://img.shields.io/badge/Tests-49%2F49-10b981?style=flat-square" alt="49/49 tests passing" />
  <a href="https://github.com/chaizedong73-arch/multi-ai-handoff-bridge/actions/workflows/portable-eval.yml"><img src="https://github.com/chaizedong73-arch/multi-ai-handoff-bridge/actions/workflows/portable-eval.yml/badge.svg" alt="Portable Eval CI" /></a>
</p>

> Hand off what **Agent A** just did to **Agent B** — **cross-product, all-local, zero API cost, zero data upload**.

If you switch between multiple local AI coding agents (Codex CLI, WorkBuddy, DeepSeek Harness, Trae, ZCode, etc.), their session histories are completely siloed. Every handoff forces you to re-explain what was changed, what was decided, and what is still pending.

**Multi-AI Handoff Bridge** reads the local session logs left by each agent, builds a lightweight searchable evidence store, and exposes an on-demand MCP tool (`get_handoff_brief`) that returns a structured **Handoff Brief** — **every item grounded with its original `events.jsonl:line` citation for instant verification**.

**Cold-start on demand and exits cleanly (no background daemon). Zero LLM calls in the pipeline. Nothing leaves your machine.**

<p align="center">
  <img src="assets/architecture-handoff.svg" alt="Multi-AI Handoff Bridge 4-stage local pipeline" width="100%" />
</p>

---

## Reliability & Evaluation Engineering (`v1.1`, 2026-12-12)

Evaluated end-to-end on TWO real local workloads — (A) personal multi-agent corpus (`3,963` blocks / `58,559` raw `events.jsonl` lines + real Git + MCP stdio) and (B) real `career` job-pipeline dogfood (`82` analyzed JDs / `246` ONNX-indexed blocks, strictly read-only) — plus **GitHub Actions CI** (`push`/`PR` running `eval/reproduce.sh --mode portable`, verified green on `ubuntu-latest` in **29 s** / **10.8 s** repro) and **clean-room zero-to-one reproduction** (**22.4 s**, exit 0):

- **Unit & contract tests**: **49/49 passing** (`test_v076.py` 19 + `test_security.py` 22 + `eval/test_eval_harness.py` 5 + `eval/test_spike_10x3.py` 3), verified on Windows-mounted WSL, clean native WSL, and GitHub Actions `ubuntu-latest`.
- **50-Task Reliability Benchmark (`eval/benchmark_v1.json` v1.2.0; Before 44-task `24392c6` → Hardened 50-task `v1.1`)**:
  - **Task success rate**: **`77.3%` (`34/44`) → `96.0%` (`48/50`)**; trajectory sequence compliance **`100.0%` (`50/50`)**.
  - **Live citation accuracy**: **`99.5%` (`1,513/1,521`) → `100.0%` (`1,855/1,855`, 0 ungrounded, 0 mismatch)**.
  - **Dispatch failure recovery rate**: **`35.7%` (`5/14`) → `71.4%` (`10/14`, 2.0×)** (2 honest remaining `F13_RECOVERY_FAILED` cases: `T23`, `T24`).
  - **Warm latency (`concurrency=1`, `N=42`)**: P50 **`1,294.7 ms`**, P95 **`1,774.4 ms`** (cold starts `[2,872.9, 4,320.0, 4,452.0] ms`).
  - Full 50-Task Report: **[docs/eval-v1.1-50tasks.md](docs/eval-v1.1-50tasks.md)**.
- **14-Class Fault Recovery Matrix (`F1`–`F14`, denominator = `42` injected failures)**:
  - **Active recovery rate**: **`78.6%` (`33/42`)** · **Safe containment (`recovered + fail-closed`)**: **`90.5%` (`38/42`)** · **Unhandled crashes**: **`0/42` (`0.0%`)** · **P50/P95**: `1,118.9 / 2,160.2 ms`.
  - **4 honest remaining gaps**: `R30` (`F10` out-of-bounds int line), `R31` (`F11` fabricated text mismatch), `R34` (`F12` 50% citation-stripped rows), `R39` (`F13` unseen compound query).
  - Report & One-Page SVG: **[docs/recovery-14class-v0.8.0.md](docs/recovery-14class-v0.8.0.md)** · **[docs/failure-distribution-v0.8.0.svg](docs/failure-distribution-v0.8.0.svg)**.
- **50-Task Cost-Quality Curve (50 real handoff tasks × 4 paths = 200 runs, exact local `tokenizer.json`, strict uniform evaluator + atomic pair-preserving cache compactor)**:
  - `single_heavy`: **`84.0%` (`42/50`)**, quality **`95.3`**, **`10,670` tok/task**, P50/P95 `1,406.8 / 1,841.3 ms`, live citations `100.0%`
  - `small_first_routing`: **`84.0%` (`42/50`)**, quality **`94.6`**, **`5,630` tok/task (`-47.2%`)**, P50/P95 `1,125.1 / 1,797.6 ms`, escalation `54%`, live citations `100.0%`
  - `cached_routing`: **`84.0%` (`42/50`)**, quality **`94.5`**, **`4,068` tok/task (`-61.9%`)**, P50/P95 **`43.8 / 1,553.5 ms`** (P50 **32.1× faster**), Brief/Embed cache hit `48% / 34%`, live citations `100.0%`
  - `small_only` (ref): `62.0%` (`31/50`), quality `90.5`, `1,906` tok/task (`-82.1%`), P50/P95 `49.9 / 275.9 ms`
  - Updated 50-Task Report & Curve SVG: **[docs/tokens-vs-success-v1.1-50tasks.md](docs/tokens-vs-success-v1.1-50tasks.md)** · **[docs/tokens-vs-success-scatter-v1.1-50tasks.svg](docs/tokens-vs-success-scatter-v1.1-50tasks.svg)** *(v0.8.0 30-call archive kept in `docs/tokens-vs-success-v0.8.0.md`)*.
- **3-Round × 20-Task Isolated Stability & Variance (`career` 82-JD Dogfood, 3 independent OS subprocesses + rebuilt ONNX indices + cold caches + randomized task orders = 240 runs)**:
  - `cached_routing`: Success **`100.00% ± 0.00%` (`s²=0.0000`)**, Tokens **`1,855.1 ± 0.00` (`s²=0.0000`, `-49.1%` vs heavy)**, P95 **`29.0 ± 1.76 ms` (`s²=3.10`, CV `6.07%`)**, cross-round flips **`0/20`**
  - `single_heavy`: Success `100.00%` (`s²=0`), Tokens `3,646.8` (`s²=0`), P95 `38.5 ± 1.95 ms` (`s²=3.81`, CV `5.07%`), flips `0/20`
  - `small_first_routing`: Success `100.00%` (`s²=0`), Tokens `1,858.5` (`s²=0`), P95 `39.9 ± 3.13 ms` (`s²=9.82`, CV `7.85%`), flips `0/20`
  - `small_only`: Success `95.00%` (`s²=0`, deterministically reproduces `C19` `F7_EMPTY_RETRIEVAL` in all 3 rounds), Tokens `1,461.5` (`s²=0`), P95 `11.5 ± 1.77 ms` (`s²=3.13`), flips `0/20`
  - Full Stability & Dogfood Reports: **[docs/stability-3x20-v1.1.md](docs/stability-3x20-v1.1.md)** · **[docs/career-dogfood-v1.0.md](docs/career-dogfood-v1.0.md)**.
- **Measurement Triplet (Hardware / Concurrency / Input distribution)**:
  - **Hardware**: `AMD Ryzen 7 8745HS` (12 logical cores), `9.7 GB RAM`, CPU-only ONNX `light` backend (`ORT 1.32.0`, `intra=1, inter=1`), `WSL2 Linux 6.18.58.1`, `Python 3.14.4`, `Node v24.15.0`.
  - **Concurrency**: `concurrency = 1` (sequential single-worker; cold vs warm separated; 3×20 stability isolates each round in a fresh OS subprocess).
  - **Input length**: 50-task benchmark chars `min=2 / P50=64.0 / P95=196.3 / max=44,801`; 50-task cost-quality chars `min=22 / P50=52.0 / P95=74.8 / max=91`; 14-class chars `min=14 / P50=40.0 / P95=43,897 / max=1,048,640`; `career` 3×20 chars `min=28 / P50=44.0 / P95=57.3 / max=63` (`82` JDs / `246` blocks).

### One-Command Clean-Room Reproduction (Environment + Command + Data + Expected Output)

**Environment**: Linux / WSL2 with `Python >= 3.10`, `Node >= 18` (for MCP stdio tests), `git`, and `pip install -r requirements.txt` (zero GPU, zero API keys, zero private data required).  
**Committed Data**: **[eval/fixtures/portable_corpus/events.jsonl](eval/fixtures/portable_corpus/events.jsonl)** (40 synthetic events + 14 sessions = 54 blocks) + this repo's Git history.  
**Clean-Room Audit**: **[docs/cleanroom-repro-v1.0.md](docs/cleanroom-repro-v1.0.md)** (verified in fresh `/tmp` clone + empty `HOME`: **22.4 s**, exit 0; documents 3 real clean-room failure points caught in `v0.8.0-eval` and fixed in `v1.0`).

```bash
# 1) Clone and install Python dependencies (skip if already installed)
git clone --branch v1.1 https://github.com/chaizedong73-arch/multi-ai-handoff-bridge.git
cd multi-ai-handoff-bridge
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 2) One-command portable reproduction (Linux / WSL / GitHub Actions CI, zero private data)
HB_VENV_PY="$PWD/.venv/bin/python" bash eval/reproduce.sh --mode portable

# Windows PowerShell wrapper (calls WSL)
powershell -NoProfile -ExecutionPolicy Bypass -File eval/reproduce.ps1 -Mode portable

# Optional: Real local 50-task corpus / 3x20 isolated stability / career 82-JD dogfood
bash eval/reproduce.sh --mode local
python eval/eval_stability_3x20.py --jd-dir /path/to/career/jobs/jd-analysis --run-dir eval/runs/stability-repro --cooldown-sec 10
```

**Expected Output (`--mode portable`, clean empty `HOME`, `hash` fallback, ~22 s)**:
```text
Ran 41 tests ... OK
Ran 8 tests ... OK
[import] {"written": 54, "skipped": 0, "byKind": {"message": 40, "change": 0, "session": 14}, "collectionCount": 54}
================ PORTABLE REPRO SUMMARY ================
Elapsed: ~22s | Embedding: hash | Tokenizer: regex_fallback
Spike Determinism : 30/30 (100.0%)
Spike Raw->Guarded: 90.0% (0 crashes) -> 80.0% (0 crashes)
3-Path single_heavy        : success=22/22 (100.0%), mean_tokens=1031 (+0.0% vs heavy)
3-Path small_first_routing : success=22/22 (100.0%), mean_tokens=671 (+35.0% vs heavy)
3-Path cached_routing      : success=22/22 (100.0%), mean_tokens=591 (+42.7% vs heavy)
3-Path small_only          : success=14/22 (63.6%),  mean_tokens=374 (+63.7% vs heavy)
========================================================
```
*(If `~/multi-ai-data/onnx/model.int8.onnx` & `tokenizer.json` are installed via `bash download-model.sh`, `--mode portable` automatically uses `Embedding: onnx | Tokenizer: tokenizer.json`, outputting `1724 / 1172 (-32.1%) / 1052 (-39.0%) / 712` tokens with identical `22/22` and `14/22` success rates.)*

Full docs: **[One-Page Public Benchmark Report](docs/BENCHMARK_REPORT.md)** · **[Release Notes (CHANGELOG)](CHANGELOG.md)** · **[PRODUCT.md](PRODUCT.md)** · **[eval/FAILURE_TAXONOMY.md](eval/FAILURE_TAXONOMY.md)** · **[docs/cleanroom-repro-v1.0.md](docs/cleanroom-repro-v1.0.md)** · **[docs/stability-3x20-v1.1.md](docs/stability-3x20-v1.1.md)** · **[docs/eval-v1.1-50tasks.md](docs/eval-v1.1-50tasks.md)**.

> **Benchmark note**: the `95.9/100` figure below is a **historical synthetic-fixture** result (2026-12-04) and is **not** used as a current reliability metric.

---

## Honest Boundaries: What It Is / Isn't

| What It Does (Verified) | What It Does Not Do |
|---|---|
| Cross-product read-only capture of sessions & file operations (with secret redaction) | Not real-time shared memory (agents do not write to a shared store) |
| Incremental lazy catch-up (line-offset watermarks; zero work when idle) | Not task dispatch / messaging (waiting for A2A ecosystem; see Roadmap) |
| 3-way hybrid retrieval (vector + keyword + structured filters) | No LLM synthesis — **delivers grounded clues + citations, not polished prose** |
| Structured brief: intent, outcomes, decisions, open threads, paths, timeline, Git evidence | Very long-horizon project recall has an upper bound (measured 78.9/100 on long-tail benchmark) |
| Line-level traceability (`events.jsonl:line` inspectable via console or API) | Closed desktop apps (e.g., ChatGPT Desktop) require an external event watcher |

**Verified / historical measurements**:
- **Current test status (2026-12-11)**: **41/41** passing (`19` pipeline/contract + `22` security-contract tests).
- **Historical regression suite (3 synthetic cases)**: **95.9 / 100** (`100.0 / 94.3 / 93.3`, 2026-12-04). See the benchmark note above: not re-run in the 2026-12-11 audit.
- **Attribution isolation (historical)**: **100%** source-agent attribution, **0%** external cross-agent leakage.
- **Real handoff tests (historical)**: `100/100` on active short/mid-range projects; `78.9/100` on long-horizon history (mechanical answer-key scoring grounded in raw log line numbers).
- **Footprint**: `~0.5 GB` peak RAM (`~470 MB` with default `light` numpy backend, zero PyTorch); historical brief generation 5–8 seconds. Current cold-start MCP call on the 3,963-block local index: **19.7 s** (N=1).

---

## 4-Stage Inspectable Architecture

```text
1. Ingest     ingest/export-corpus.mjs — read-only export of local agent sessions (with secret redaction)
                 └─ optional: external event watcher events.jsonl (incremental catch-up)
2. Normalize  events_to_corpus.py — idempotent JSONL corpus with line-offset watermarks
3. Retrieve   store_light.py — docs.jsonl + emb.npy + pure numpy fusion (zero PyTorch)
                 └─ embeddings: local ONNX (int8 default; optional fp32 bit-compatible with ST)
4. Brief      handoff_brief.py — structured Handoff Brief with events.jsonl:line citations + optional Git/changelog evidence
```

Default storage backend is `light` (pure `numpy`, `~470 MB`); legacy `MULTI_AI_STORE=seekdb` remains available for comparison.

---

## Quick Start

**Prerequisites**: Windows + WSL2 (Ubuntu with `python3` and `node`).

```bash
# Inside WSL, at the repository root
bash install.sh                                  # creates venv + installs deps + int8 ONNX model + self-check

# Export local agent sessions (built-in: DeepSeek Harness / WorkBuddy / Codex CLI)
node ingest/export-corpus.mjs --out ingest/out/corpus.jsonl

# Import into the local search store (full import once; incremental catch-up afterwards)
"$HOME/handoff-bridge-venv/bin/python" backend/importer.py

# Generate a sample handoff brief
"$HOME/handoff-bridge-venv/bin/python" backend/handoff_brief.py \
  --intent "Agent B takes over project X from Agent A" \
  --topic "project-name keywords" --src agentA --dst agentB \
  --out /tmp/brief.md
```

**Optional Inspection Console**: Double-click `start-bridge.cmd` on Windows and open `http://localhost:8765` to inspect all four pipeline stages and trace any citation back to its raw log line. Stop with `stop-bridge.cmd`.

---

## Connect via MCP (Recommended)

Register the stdio MCP tool `get_handoff_brief` (parameters: `src`, `dst`, `topic`, `intent`, optional `repo_dirs`). The receiving AI invokes it automatically on handoff without needing a running background service:

<details>
<summary>Codex CLI (<code>~/.codex/config.toml</code>)</summary>

```toml
[mcp_servers.handoff-bridge]
command = "node"
args = ["<repo-path>/mcp/handoff-bridge-mcp.mjs"]
env = { HB_AGENT = "codex", HB_TIMEOUT_MS = "300000" }
```
</details>

<details>
<summary>ZCode (<code>~/.zcode/cli/config.json</code> → <code>mcp.servers</code>)</summary>

```json
"handoff-bridge": {
  "command": "node",
  "args": ["<repo-path>/mcp/handoff-bridge-mcp.mjs"],
  "env": { "HB_AGENT": "zcode", "HB_TIMEOUT_MS": "300000" }
}
```
</details>

<details>
<summary>Trae / Generic stdio MCP Clients</summary>

```json
{
  "command": "node",
  "args": ["<repo-path>/mcp/handoff-bridge-mcp.mjs"],
  "env": { "HB_AGENT": "trae", "HB_TIMEOUT_MS": "300000" }
}
```
</details>

**Useful Environment Variables**:
- `HB_CATCHUP=0` — disable pre-brief incremental catch-up (recommended for read-only evals/audits)
- `MULTI_AI_EVENTS` — path to an external `events.jsonl` stream (optional)
- `HB_REPO_DIRS` / `--repo-dir` — attach read-only Git commit & changelog evidence (`HB_REPO_EVIDENCE=0` to disable)
- `HB_REGISTRY` — optional process registry directory (skipped if unset)

---

## Privacy Stance

- **100% local**: No LLM calls, no telemetry, no cloud sync (embeddings run locally via ONNX).
- **Read-only + redaction**: Secret patterns are masked before hitting the corpus; raw logs stay untouched.
- **Zero user data in repo**: `events.jsonl`, corpus, and vector indices live strictly in your local data directory.

---

## Supported Agent Adapters

- **Built-in**: DeepSeek Harness, WorkBuddy, Codex CLI.
- **Extensible**: Add adapters for Claude Code, Cursor, ChatGPT Desktop, or other local agents via `ingest/lib/session-index.mjs` — PRs welcome!

---

## Highlights & Changelog

- **`v0.7.6`** (2026-12-04):
  - **Strict attribution isolation**: Handoff sections display only `src`/`dst` agents with dedicated quota for the handing-off agent; 100% attribution accuracy and 0% cross-agent leakage.
  - **Historical 14-day window & read-only fallback recall**: Automatically anchors historical projects to their latest active 14-day window; falls back read-only to raw event streams when needed (bounded at 64 MiB / 200k lines).
  - **Read-only Git & changelog evidence (Section ⑩)**: Topic-filtered commits & maintenance logs (`--repo-dir` / `HB_REPO_DIRS` / MCP `repo_dirs`).
  - **Hardened process lifecycle**: Independent `setsid --wait` process group with atomic PGID publication and verified `TERM/KILL` cleanup on timeout.
  - **Verification**: 18 unit tests passing; 3-case regression average improved to **95.9 / 100**.
- **`v0.7.2`** (2026-11-12): Memory footprint cut from 1458 MB → 472 MB (`light` backend), time-window retrieval, MCP integration, initial public release.

Run tests locally (inside WSL):

```bash
cd backend
python -m unittest test_v076.py -v
python -m unittest test_security.py -v
python run_eval_suite.py   # historical synthetic fixtures; requires matching synthetic events
```

---

## Roadmap

- **Optional local small-LLM synthesis** (e.g., Qwen 4B class) to improve long-horizon summarization while keeping the all-local / zero-API-cost guarantee.
- **More built-in session adapters** (Claude Code, Cursor, OpenCode, etc.).
- **A2A integration** as the verifiable evidence layer once agent-to-agent protocols mature.

---

## More Local-First AI Tools by Me

| Project | Description |
|---|---|
| **[dsh-reading-comfort](https://github.com/chaizedong73-arch/dsh-reading-comfort)** | Pure CSS WorkBuddy-inspired light theme for DeepSeek Harness ([Live Demo](https://chaizedong73-arch.github.io/dsh-reading-comfort/)) |
| **[agent-subtitle-workflow](https://github.com/chaizedong73-arch/agent-subtitle-workflow)** | Zero-setup AI Agent Skill for extracting audio/video subtitles with transparent cost control |
| **[audio-memory](https://github.com/chaizedong73-arch/audio-memory)** | Local voice recording, transcription, PPT OCR & read-only MCP memory gateway |

## License

[MIT](LICENSE)
