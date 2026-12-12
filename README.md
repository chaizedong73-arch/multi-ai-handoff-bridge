# Multi-AI Handoff Bridge

<p align="left">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="left">
  <img src="https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square" alt="MIT License" />
  <img src="https://img.shields.io/badge/MCP-stdio-0ea5e9?style=flat-square" alt="MCP stdio" />
  <img src="https://img.shields.io/badge/LLM_Calls-0_(All--Local)-10b981?style=flat-square" alt="Zero LLM Calls" />
  <img src="https://img.shields.io/badge/Peak_RAM-~0.5_GB-6366f1?style=flat-square" alt="Peak RAM ~0.5 GB" />
  <img src="https://img.shields.io/badge/Tests-41%2F41-10b981?style=flat-square" alt="41/41 tests passing" />
</p>

> Hand off what **Agent A** just did to **Agent B** — **cross-product, all-local, zero API cost, zero data upload**.

If you switch between multiple local AI coding agents (Codex CLI, WorkBuddy, DeepSeek Harness, Trae, ZCode, etc.), their session histories are completely siloed. Every handoff forces you to re-explain what was changed, what was decided, and what is still pending.

**Multi-AI Handoff Bridge** reads the local session logs left by each agent, builds a lightweight searchable evidence store, and exposes an on-demand MCP tool (`get_handoff_brief`) that returns a structured **Handoff Brief** — **every item grounded with its original `events.jsonl:line` citation for instant verification**.

**Cold-start on demand and exits cleanly (no background daemon). Zero LLM calls in the pipeline. Nothing leaves your machine.**

<p align="center">
  <img src="assets/architecture-handoff.svg" alt="Multi-AI Handoff Bridge 4-stage local pipeline" width="100%" />
</p>

---

## Productization Status (Project C, 2026-12-11)

Audited end-to-end on a real local install, not a fixture-only demo:

- **41/41 tests pass** (`test_v076.py` 19 + `test_security.py` 22).
- **Real local index**: 3,963 searchable blocks across 8 source labels; the built-in collectors discover **147** sessions (79 active in the last 14 days).
- **Real MCP call**: `initialize` → `tools/list` → `tools/call` succeeded; a cold-start `get_handoff_brief` took **19,700 ms** and returned 27,743 bytes on the 3,963-block index (single sample, not a P95).
- **Honest gap list**: only one MCP tool today; multi-step orchestration, reranking, citation verification, metrics and one-command install are not yet productized.

The milestone plan and acceptance criteria are in **[PRODUCT.md](PRODUCT.md)**; reproducible audit evidence is in **[docs/audit-2026-12-11.md](docs/audit-2026-12-11.md)**.

> **Benchmark note**: the `95.9/100` figure below is a **historical synthetic-fixture** result (2026-12-04). `eval_brief.py` needs matching synthetic events that are not in this repo, so it was **not** re-run in this audit and is **not** used as a current product metric.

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
