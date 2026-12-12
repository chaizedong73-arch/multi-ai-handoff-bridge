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
</p>

> Hand off what **Agent A** just did to **Agent B** — **cross-product, all-local, zero API cost, zero data upload**.

If you switch between multiple local AI coding agents (Codex CLI, WorkBuddy, DeepSeek Harness, Trae, ZCode, etc.), their session histories are completely siloed. Every handoff forces you to re-explain what was changed, what was decided, and what is still pending.

**Multi-AI Handoff Bridge** reads the local session logs left by each agent, builds a lightweight searchable evidence store, and exposes an on-demand MCP tool (`get_handoff_brief`) that returns a structured **Handoff Brief** — **every item grounded with its original `events.jsonl:line` citation for instant verification**.

**Cold-start on demand and exits cleanly (no background daemon). Zero LLM calls in the pipeline. Nothing leaves your machine.**

<p align="center">
  <img src="assets/architecture-handoff.svg" alt="Multi-AI Handoff Bridge 4-stage local pipeline" width="100%" />
</p>

---

## Reliability & Evaluation Baseline (Project C, 2026-12-11)

Audited end-to-end on a real local corpus with a **44-task trajectory-level benchmark** (`eval/benchmark_v1.json`) and **14-class failure taxonomy** (`eval/FAILURE_TAXONOMY.md`), zero production-code edits:

- **Unit & contract tests**: **49/49 passing** (`test_v076.py` 19 + `test_security.py` 22 + `eval/test_eval_harness.py` 5 + `eval/test_spike_10x3.py` 3).
- **48h Spike (10 real tasks × 3 fault classes = 30 deterministic cells, verdict `CONTINUE`)**:
  - **Raw v0.7.6 → Guarded Multi-Strategy**: recovery rate **`0.0%` (`0/30`, 17 crashes) → `56.7%` (`17/30`, 0 crashes, 9 safe fail-closed)**; P95 latency **`73,170.4 ms → 6,947.9 ms`** (`-10.5×`, `concurrency=1`, input chars `min=22 / P50=46.0 / P95=58,623.9 / max=74,200`).
  - **Kill criteria**: deterministic reproducibility **`30/30` (`100.0%`)** across 2 full runs; real L1/L2/L3 discrimination (`L1=100% / L2=33.3% / L3=22.2%`), surfacing `F10_CITATION_UNGROUNDED` (L2 schema drift), `F7_EMPTY_RETRIEVAL` (L2 tail-buried topic), and `F4_CONTEXT_OVERFLOW` (L3 latency SLA).
  - Full 10×3 matrix & one-page failure distribution: **[docs/spike-10x3-report.md](docs/spike-10x3-report.md)** · **[docs/spike-10x3-distribution.svg](docs/spike-10x3-distribution.svg)**.
- **Task success rate**: **77.3% (`34 / 44`)** across 5 families (`handoff_brief` 14/14, `dispatch` 4/10, `git_grounding` 5/6, `guardrail` 4/7, `mcp_stdio` 7/7); trajectory sequence compliance **100.0% (`44 / 44`)**.
- **Live citation accuracy**: **99.5% (`1,513 / 1,521`)** verified directly against 58,559 raw `events.jsonl` lines, `git show`, and repo log files (`8` ungrounded, `0` content mismatches).
- **Failure recovery rate (dispatch)**: **35.7% (`5 / 14`)** — 14/21 subtasks failed round-1 quality gates and triggered strategy-switch requery; 5 recovered on round 2.
- **Latency (`concurrency=1`)**: warm Python **P50 = 2,288.2 ms / P95 = 3,430.9 ms** (`N=36`); cold start samples `8,020.7 ms` (Python), `13,769.0 ms` (MCP), `31,769.0 ms` (MCP 32 KiB overflow).
- **Measurement triplet (Hardware / Concurrency / Input distribution)**:
  - **Hardware**: `AMD Ryzen 7 8745HS` (12 logical cores), `9.7 GB RAM`, CPU-only ONNX `light` backend (`ORT 1.32.0`, `intra=1, inter=1`), `WSL2 Linux 6.18.58.1`, `Python 3.14.4`, `Node v24.15.0`.
  - **Concurrency**: `concurrency = 1` (sequential single-worker; cold vs warm reported separately).
  - **Input length**: 44 task inputs `min=2 / P50=58.0 / P95=207.5 / max=44,801 chars` (`est. tokens min=1 / P50=20.0 / P95=27.7 / max=14,000`); `3,963` indexed blocks / `58,559` raw event lines.
- **4 real baseline failure classes surfaced (`10 / 44` tasks)**: `F13_RECOVERY_FAILED` (6), `F14_GUARDRAIL_BREACH` prompt-injection heading escape (2), `F10_CITATION_UNGROUNDED` unnamed multi-repo log lines (1), `F4_CONTEXT_OVERFLOW` unbounded 82.5 KiB brief on 44.8 KiB input (1).

Roadmap: **[PRODUCT.md](PRODUCT.md)** · Failure Taxonomy: **[eval/FAILURE_TAXONOMY.md](eval/FAILURE_TAXONOMY.md)** · Baseline Report: **[docs/eval-baseline-2026-12-11.md](docs/eval-baseline-2026-12-11.md)** · M1 Audit: **[docs/audit-2026-12-11.md](docs/audit-2026-12-11.md)**.

> **Benchmark note**: the `95.9/100` figure below is a **historical synthetic-fixture** result (2026-12-04). `eval_brief.py` needs matching synthetic events that are not in this repo, so it is **not** used as a current reliability metric.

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
