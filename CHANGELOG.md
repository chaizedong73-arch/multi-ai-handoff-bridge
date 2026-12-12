# Changelog / Release Notes

All notable releases of **Multi-AI Handoff Bridge** are documented here. Every performance metric is derived from real execution logs with its Hardware / Concurrency / Input-Length Distribution Triplet.

---

## [v1.1] - 2026-12-12 · Public Benchmark Report, GitHub Actions CI, 3x20 Stability & 50-Task Cost-Quality Curve

### Added
- **One-Page Public Benchmark Report**: [`docs/BENCHMARK_REPORT.md`](docs/BENCHMARK_REPORT.md) covering methodology, full measurement triplet, before/after reliability deltas, 14-class recovery, 50-task cost-quality curve, 3x20 stability variance, and 5 honest unmitigated limitations.
- **GitHub Actions Portable CI**: [`.github/workflows/portable-eval.yml`](.github/workflows/portable-eval.yml) runs `eval/reproduce.sh --mode portable` on every `push` and `pull_request` (`ubuntu-latest`, Python 3.12 + Node 22, full git history, uploads artifacts). Verified green in **34 s** (`10.8 s` portable repro, `49/49` tests OK).
- **3-Round x 20-Task Isolated Stability Suite**: [`eval/eval_stability_3x20.py`](eval/eval_stability_3x20.py) & [`docs/stability-3x20-v1.1.md`](docs/stability-3x20-v1.1.md) — 3 independent OS subprocesses + rebuilt ONNX indices + cold L1/L2 caches + randomized task order (`240` runs on `career` 82-JD dogfood):
  - `cached_routing`: Success **`100.00%` (`s^2=0.0000`)**, Tokens **`1,855.1` (`s^2=0.0000`, `-49.1%`)**, P95 **`29.0 +/- 1.76 ms` (`s^2=3.10`, CV `6.07%`)**, cross-round flips **`0/20`**.
  - `small_only`: deterministically reproduces `C19` (`F7_EMPTY_RETRIEVAL`) across all 3 rounds (`95.00%`, `s^2=0.0000`, flips `0/20`).
- **50-Task Reliability Benchmark (`v1.2.0`) & Updated 50-Task Cost-Quality Curve**:
  - Expanded [`eval/benchmark_v1.json`](eval/benchmark_v1.json) from `44 -> 50` real tasks (`T45–T50`): **`48/50 (96.0%)`** success, **`1,855/1,855 (100.0%)`** live citations, warm P50/P95 `1,294.7 / 1,774.4 ms` ([`docs/eval-v1.1-50tasks.md`](docs/eval-v1.1-50tasks.md)).
  - Expanded 3-path cost-quality curve to **50 tasks x 4 paths = 200 real runs** ([`docs/tokens-vs-success-v1.1-50tasks.md`](docs/tokens-vs-success-v1.1-50tasks.md), [`docs/tokens-vs-success-scatter-v1.1-50tasks.svg`](docs/tokens-vs-success-scatter-v1.1-50tasks.svg)): `cached_routing` holds exact parity with `single_heavy` (`84.0%`, `42/50`, `100.0%` live citations) at **`-61.9%`** tokens (`10,670 -> 4,068`) and **`32.1x`** faster P50 (`1,406.8 -> 43.8 ms`).

### Fixed
- **Cache Evaluator & Compactor Root-Cause Fixes (`eval/eval_three_paths.py`)**:
  - Removed the `is_cache_delta` quality-check exemption so cached hits are judged under the exact same strict quality criteria as fresh runs (prevents negative-cache inflation).
  - Replaced naive line-slicing cache compaction with atomic pair-preserving `_compact_cached_brief()` so item text and `<- events.jsonl:line` citation lines are never orphaned (`0` `F11_CITATION_MISMATCH`).
- **README Reproduction URLs**: Verified all `git clone` commands point directly to `https://github.com/chaizedong73-arch/multi-ai-handoff-bridge.git` with zero placeholders and added the live GitHub Actions CI badge.

---

## [v1.0] - 2026-12-12 · Clean-Room Zero-to-One Reproduction & Real Workload Dogfood

### Added
- **Clean-Room Zero-to-One Reproduction Audit** ([`docs/cleanroom-repro-v1.0.md`](docs/cleanroom-repro-v1.0.md)): Verified in a fresh `/tmp` clone + empty `HOME` (**`22.4 s`** / `23.4 s` incl. clone, exit 0, `49/49` tests, `30/30` Spike determinism).
- **Real `career` 82-JD 20-Task Dogfood** ([`eval/eval_career_dogfood.py`](eval/eval_career_dogfood.py), [`docs/career-dogfood-v1.0.md`](docs/career-dogfood-v1.0.md)): Strictly read-only indexing of 82 real JDs (`246` ONNX blocks), `cached_routing` **`20/20 (100.0%)`**, **`1,855` tok/task (`-49.1%`)**, **P95 `47.5 ms`**, `100.0%` live citations.

### Fixed
- **WSL UNC Path Mapping (`mcp/handoff-bridge-mcp.mjs`)**: Fixed `winToWsl()` to map `\\wsl.localhost\<distro>\...` and `\\wsl$\<distro>\...` UNC paths, resolving 3 timeout test failures in native WSL clones (`49/49` passing).
- **Preflight & Fallback Visibility (`eval/reproduce.py`)**: Added `check_preflight_deps()` with actionable install guidance and explicit summary reporting of `elapsed`, `embedding_mode`, and `tokenizer_mode`.

---

## [v0.8.0-eval] - 2026-12-12 · Reliability Hardening, 14-Class Recovery Matrix & 3-Path Pareto Scatter

### Added
- **4-Layer 14-Class Failure Taxonomy & 44-Task Benchmark** (`eval/FAILURE_TAXONOMY.md`, `eval/benchmark_v1.json`, `eval/run_benchmark.py`, `eval/run_mcp_eval.mjs`).
- **48h Deterministic 10x3 Spike** (`eval/spike_10x3.py`, `docs/spike-10x3-report.md`, `docs/spike-10x3-distribution.svg`): `30/30 (100%)` two-pass determinism; Raw `0%` (`17` crashes, P95 `73.2 s`) -> Guarded `56.7%` (`0` crashes, P95 `6.9 s`).
- **14-Class 42-Injection Recovery Matrix** (`eval/eval_14class_recovery.py`, `docs/recovery-14class-v0.8.0.md`, `docs/failure-distribution-v0.8.0.svg`): `78.6%` active recovery, `90.5%` safe containment, `0` crashes, 4 honest unmitigated gaps.
- **3-Path Cost-Quality Scatter** (`eval/eval_three_paths.py`, `docs/tokens-vs-success-v0.8.0.md`, `docs/tokens-vs-success-scatter-v0.8.0.svg`): `96.7%` parity across `30` calls with `-64.5%` tokens and `22.5x` faster P50.
- **One-Command Portable Reproducer** (`eval/reproduce.py`, `eval/reproduce.sh`, `eval/reproduce.ps1`, `eval/fixtures/portable_corpus/events.jsonl`).

### Hardened
- `backend/handoff_brief.py`: Header prompt-injection sanitization, head+tail 16-token budget, `_safe_retrieve` transient retry/facet isolation/row quarantine, 60 KiB output cap, explicit `repo_dirs` isolation.
- `backend/repo_evidence.py`: Repo-qualified `log:<file>:<line> · <repo>` citations.
- `backend/dispatch.py`: Transient retry, structured `errorCode`, broadened cross-source requery.
- `mcp/handoff-bridge-mcp.mjs`: JSON-RPC `-32700/-32600/-32602` validation & input byte caps.

---

## [v0.7.2] - 2026-11-11 · Initial Public Release
- Initial public release with zero-PyTorch `light` numpy backend (`~0.5 GB` peak RAM), MCP stdio shell, and local read-only console.
