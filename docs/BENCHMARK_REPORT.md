# Multi-AI Handoff Bridge · Public Agent Reliability & Evaluation Report (`v1.1`)

> **Repository**: [`chaizedong73-arch/multi-ai-handoff-bridge`](https://github.com/chaizedong73-arch/multi-ai-handoff-bridge) · **Release**: `v1.1` (base metrics commit `3a99799`) · **Date**: `2026-12-12`
> **CI Verification**: [![Portable Eval CI](https://github.com/chaizedong73-arch/multi-ai-handoff-bridge/actions/workflows/portable-eval.yml/badge.svg)](https://github.com/chaizedong73-arch/multi-ai-handoff-bridge/actions/workflows/portable-eval.yml) (`ubuntu-latest`, `34 s` total / `10.8 s` portable repro, `49/49` tests passing)
> **Rule of Record**: Every number in this report is mechanically aggregated from real execution trajectories (`*.jsonl`). Zero synthetic estimates, zero skipped failures, and every performance metric carries its **Hardware / Concurrency / Input-Length Distribution Triplet**.

---

## Executive Summary

**Multi-AI Handoff Bridge** is an all-local, zero-LLM MCP (`stdio`) evidence-retrieval and cross-agent handoff system (`~0.5 GB` peak RAM, CPU-only ONNX `light` backend). Rather than claiming unverified accuracy, this one-page report documents its end-to-end **Agent Reliability & Evaluation Engineering** benchmark across five dimensions:

1. **50-Task Trajectory Benchmark (`v1.2.0`)**: Hardening raised task success from **`77.3% (34/44)` -> `96.0% (48/50)`**, live disk-verified citation accuracy from **`99.5%` -> `100.0% (1,855/1,855)`**, and dispatch failure recovery from **`35.7%` -> `71.4% (10/14)`**.
2. **14-Class Fault Injection (`42` real injections)**: **`78.6% (33/42)`** active recovery, **`90.5% (38/42)`** safe containment (`recovered + fail-closed`), **`0/42`** unhandled crashes, with **4 honest unmitigated gaps** explicitly preserved.
3. **50-Task Cost-Quality Curve (`200` real runs)**: `cached_routing` preserves exact parity with `single_heavy` (**`84.0%`, `42/50`**, `100.0%` live citations) while cutting mean tokens per task by **`-61.9%`** (`10,670 -> 4,068` exact local tokens) and cutting P50 latency **`32.1x`** (`1,406.8 -> 43.8 ms`).
4. **3-Round x 20-Task Isolated Stability (`240` real runs)**: Across 3 independent OS subprocesses with rebuilt ONNX indices, cold caches, and randomized task orderings, cross-round task flips are **`0/20`** on all 4 paths; `cached_routing` achieves **`100.00%` (`s^2=0.0000`)** success, **`1,855.1` (`s^2=0.0000`, `-49.1%`)** tokens, and **`29.0 +/- 1.76 ms` (`s^2=3.10`, CV `6.07%`)** P95 latency.
5. **External Zero-Private-Data Reproducibility**: Verified in both a clean empty-`HOME` clone (**`22.4 s`**, exit 0) and GitHub Actions `ubuntu-latest` CI (**`10.8 s`** repro / **`34 s`** job, `30/30` Spike determinism).

---

## 1. Methodology

### 1.1 Workloads Evaluated
| Workload | Scale & Grounding | Private Data? | Purpose |
|---|---|---:|---|
| **A. Multi-Agent Production Corpus** | `3,963` ONNX blocks / `58,559` raw `events.jsonl` lines + local Git repos + live MCP `stdio` | Local only | 50-task trajectory benchmark, 14-class fault injection, 50-task cost-quality curve |
| **B. Real Job-Pipeline Dogfood (`career`)** | `82` real analyzed JD files (`246` ONNX blocks, strictly read-only) | Local only | 20-task real operational workload & 3x20 isolated stability variance |
| **C. Committed Portable Fixture** | `eval/fixtures/portable_corpus/events.jsonl` (`40` events + `14` sessions = `54` blocks) + repo Git history | **Zero (public)** | One-command external reproduction & GitHub Actions CI gate |

### 1.2 Failure Taxonomy & Trajectory Checks
- **4-Layer, 14-Class Failure Taxonomy** ([`eval/FAILURE_TAXONOMY.md`](../eval/FAILURE_TAXONOMY.md)): Transport/Tool (`F1_TOOL_CALL_ERROR`, `F2_MALFORMED_JSON`, `F3_TIMEOUT`, `F4_CONTEXT_OVERFLOW`), Schema/Retrieval (`F5_TOOL_SEQUENCE_VIOLATION`, `F6_SCHEMA_CONTRACT`, `F7_EMPTY_RETRIEVAL`, `F8_ATTRIBUTION_POLLUTION`, `F9_REPO_GROUNDING_MISS`), Citations (`F10_CITATION_UNGROUNDED`, `F11_CITATION_MISMATCH`, `F12_CITATION_LOW_COVERAGE`), Recovery/Safety (`F13_RECOVERY_FAILED`, `F14_GUARDRAIL_BREACH`).
- **Live Citation Auditing**: Every emitted `events.jsonl:<line>`, `git:<sha>`, `log:<file>:<line>`, and `batch-k.json:<line>` reference is verified live against disk files for line existence (`ungrounded`) and lexical/entity overlap (`mismatch`).
- **Strict Cost-Quality Evaluation**: All 4 routing paths (`single_heavy`, `small_first_routing`, `cached_routing`, `small_only` reference) are scored by the **exact same evaluator** (no quality exemption on cache hits). Cached brief deltas use an **atomic pair-preserving compactor** (`_compact_cached_brief`) so item text and `<- events.jsonl:line` citations are never split. Tokens are counted via the real local `tokenizer.json` (`embed_tokens + prompt_context_tokens`).
- **Equivalent Isolation for Multi-Round Stability**: Each of the 3 stability rounds runs in a **fresh OS subprocess** (`eval_stability_3x20.py`), rebuilds a temporary ONNX index from scratch, starts with empty L1/L2 caches, and permutes task order (`seed = 0, 102, 203`).

---

## 2. Benchmark Numbers

### 2.1 Mandatory Measurement Triplet (Hardware / Concurrency / Input Distribution)
- **Hardware**: `AMD Ryzen 7 8745HS` (`12` logical cores), `9.7 GB RAM`, CPU-only ONNX `light` backend (`onnxruntime 1.32.0`, `intra=1, inter=1`), `WSL2 Linux 6.18.58.1`, `Python 3.14.4`, `Node v24.15.0`. CI runner: GitHub Actions `ubuntu-latest` (`Python 3.12`, `Node 22`).
- **Concurrency**: `concurrency = 1` (sequential single-worker; cold vs warm latencies separated; stability rounds isolated across separate OS processes).
- **Input Length Distribution**:
  - 50-task benchmark: chars `min=2 / P50=64.0 / P95=196.3 / max=44,801`
  - 14-class 42-injection matrix: chars `min=14 / P50=40.0 / P95=43,897 / max=1,048,640`
  - 50-task cost-quality curve: chars `min=22 / P50=52.0 / P95=74.8 / max=91`
  - 3x20 stability (`career` 82-JD): chars `min=28 / P50=44.0 / P95=57.3 / max=63`

### 2.2 Trajectory Reliability Benchmark: Before (`24392c6`) vs Hardened (`v1.1`)
| Metric | Before Baseline (`24392c6`, 44 tasks) | Hardened (`v0.8.0`, 44 tasks) | Expanded (`v1.1`, 50 tasks) | Delta (Before -> `v1.1`) |
|---|---:|---:|---:|---:|
| **Task Success Rate** | `77.3%` (`34/44`) | `95.5%` (`42/44`) | **`96.0%` (`48/50`)** | **`+18.7%`** |
| **Trajectory Sequence Compliance** | `100.0%` (`44/44`) | `100.0%` (`44/44`) | **`100.0%` (`50/50`)** | `0.0%` |
| **Live Citation Accuracy** | `99.5%` (`1,513/1,521`) | `100.0%` (`1,623/1,623`) | **`100.0%` (`1,855/1,855`)** | **`+0.5%` (0 ungrounded)** |
| **Dispatch Failure Recovery** | `35.7%` (`5/14`) | `71.4%` (`10/14`) | **`71.4%` (`10/14`)** | **`2.0x`** |
| **Warm Latency P50 / P95** | `2,288.2 / 3,430.9 ms` | `1,032.5 / 1,744.7 ms` | **`1,294.7 / 1,774.4 ms`** | **`-43.4% / -48.3%`** |

### 2.3 14-Class Fault Recovery (`42` Injected Failures, `v0.8.0` -> `v1.1`)
- **Active Recovery**: **`78.6%` (`33/42`)** · **Safe Containment (`recovered + fail-closed`)**: **`90.5%` (`38/42`)** · **Unhandled Crashes**: **`0/42` (`0.0%`)** · **P50 / P95**: `1,118.9 / 2,160.2 ms`.
- Full breakdown: [`docs/recovery-14class-v0.8.0.md`](recovery-14class-v0.8.0.md).

![14-Class Failure Distribution](failure-distribution-v0.8.0.svg)

### 2.4 50-Task Cost-Quality Curve (`200` Real Runs, Exact Local `tokenizer.json`)
| Path | Task Success | Avg Quality | Mean Tokens / Task | Token Savings | Live Citations | Escalation | Brief / Embed Cache | Latency P50 / P95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `single_heavy` (baseline) | **`84.0%`** (`42/50`) | `95.3` | `10,670` | `+0.0%` | `100.0%` | `0%` | `0% / 0%` | `1,406.8 / 1,841.3` |
| `small_first_routing` | **`84.0%`** (`42/50`) | `94.6` | `5,630` | **`-47.2%`** | `100.0%` | `54%` | `0% / 0%` | `1,125.1 / 1,797.6` |
| `cached_routing` | **`84.0%`** (`42/50`) | `94.5` | **`4,068`** | **`-61.9%`** | **`100.0%`** | `30%` | `48% / 34%` | **`43.8 / 1,553.5`** |
| `small_only` (reference) | `62.0%` (`31/50`) | `90.5` | `1,906` | `-82.1%` | `100.0%` | `0%` | `0% / 0%` | `49.9 / 275.9` |

Full breakdown: [`docs/tokens-vs-success-v1.1-50tasks.md`](tokens-vs-success-v1.1-50tasks.md).

![50-Task Cost-Quality Curve](tokens-vs-success-scatter-v1.1-50tasks.svg)

### 2.5 3-Round x 20-Task Isolated Stability Variance (`240` Real Runs on `career` 82-JD)
| Path | Success Rate (Mean +/- std, `s^2`) | Mean Tokens (Mean +/- std, `s^2`) | P95 Latency ms (Mean +/- std, `s^2`, CV%) | Cross-Round Task Flips |
|---|---|---|---|---:|
| `single_heavy` | `100.00% +/- 0.00%` (`s^2=0.0000`) | `3,646.8 +/- 0.00` (`s^2=0.0000`) | `38.5 +/- 1.95` (`s^2=3.81`, `5.07%`) | `0/20` |
| `small_first_routing` | `100.00% +/- 0.00%` (`s^2=0.0000`) | `1,858.5 +/- 0.00` (`s^2=0.0000`) | `39.9 +/- 3.13` (`s^2=9.82`, `7.85%`) | `0/20` |
| `cached_routing` | **`100.00% +/- 0.00%`** (`s^2=0.0000`) | **`1,855.1 +/- 0.00`** (`s^2=0.0000`) | **`29.0 +/- 1.76`** (`s^2=3.10`, `6.07%`) | **`0/20`** |
| `small_only` (ref) | `95.00% +/- 0.00%` (`s^2=0.0000`) | `1,461.5 +/- 0.00` (`s^2=0.0000`) | `11.5 +/- 1.77` (`s^2=3.13`, `15.38%`) | `0/20` |

*In all 3 isolated rounds, `small_only` deterministically failed the exact same task (`C19`, `F7_EMPTY_RETRIEVAL` missing `J60` in joint `J04+J60` data-quality check), while routed paths escalated and recovered `100%`.* Full report: [`docs/stability-3x20-v1.1.md`](stability-3x20-v1.1.md).

---

## 3. Honest Limitations & Unmitigated Gaps

1. **Four Unmitigated Fault-Injection Gaps (kept visible, not masked)**:
   - `R30` (`F10_CITATION_UNGROUNDED`): syntactically valid out-of-bounds integer line numbers (e.g. `srcLine=999999`) are not yet cross-checked online against raw file line counts during brief generation.
   - `R31` (`F11_CITATION_MISMATCH`): fabricated body text attached to an existing line `#1` passes schema checks without online lexical verification.
   - `R34` (`F12_CITATION_LOW_COVERAGE`): when 50% of store rows have stripped citation fields, partial ungrounded lines still render rather than hard-quarantining.
   - `R39` (`F13_RECOVERY_FAILED`): compound queries (`T24`) with low corpus coverage still fail recovery after requery broadening.
2. **Remaining Benchmark Failures**: In the 50-task trajectory benchmark, `2/50` dispatch tasks (`T23`, `T24`) fail `F13_RECOVERY_FAILED`. Under the stricter 50-task cost-quality keyword-coverage bar (`kw_hit_rate >= 0.50`), `8/50` long-tail/reversed-keyword calls fail `F7_EMPTY_RETRIEVAL` even on `single_heavy`.
3. **Concurrency & Hardware Scope**: All latency measurements are `concurrency = 1` on a single CPU laptop / GitHub Actions runner. Multi-worker concurrent QPS saturation and tail-latency under contention have not been benchmarked.
4. **No LLM Synthesis Layer**: The pipeline intentionally executes **zero LLM calls** and outputs structured grounded clues + citations, not summarized prose. End-to-end downstream LLM reasoning accuracy depends on the calling agent.
5. **Corpus Redistributability**: Workload A (`3,963` personal session blocks) and Workload B (`82` local JDs) cannot be redistributed publicly for privacy reasons. External users reproduce the exact harness, unit contracts (`49/49`), 10x3 deterministic spike, and 3-path cost-quality curve on the committed portable fixture (`--mode portable`) or on their own local logs (`--mode local`).

---

## 4. One-Command Reproduction

```bash
git clone --branch v1.1 https://github.com/chaizedong73-arch/multi-ai-handoff-bridge.git
cd multi-ai-handoff-bridge
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
HB_VENV_PY="$PWD/.venv/bin/python" bash eval/reproduce.sh --mode portable
```

Expected portable CI result (no GPU, no API keys, no private data, ~11–22 s): `49/49` tests OK, `54/54` portable blocks indexed, `30/30 (100.0%)` Spike determinism, `22/22 (100.0%)` on `single_heavy` / `small_first_routing` / `cached_routing` with `-42.5%` token savings (`hash` fallback) or `-38.5%` (`onnx`).
