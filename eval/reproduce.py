#!/usr/bin/env python3
"""Project C (v0.8.0-eval) · One-Command Reproducible Evaluation Entrypoint.

Supports TWO modes:
  --mode portable (default): 100% self-contained, zero private data, zero API keys, zero GPU.
      Builds an isolated temporary light index from eval/fixtures/portable_corpus/events.jsonl
      (uses local ONNX if present, else deterministic hash embeddings), runs all unit tests,
      14-class fault recovery checks, 3-path tokens-vs-success scatter, and renders SVGs.
  --mode local: runs against the real local production index (~/multi-ai-data) to reproduce
      the full real-corpus numbers reported in docs/recovery-14class-v0.8.0.md and
      docs/tokens-vs-success-v0.8.0.md.

Usage:
  python eval/reproduce.py --mode portable
  python eval/reproduce.py --mode local
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
FIXTURE_EVENTS = EVAL_DIR / "fixtures" / "portable_corpus" / "events.jsonl"


def run_step(label: str, cmd: list[str], cwd: Path, env: dict[str, str]) -> None:
    print(f"\n[reproduce] >>> {label}", flush=True)
    r = subprocess.run(cmd, cwd=str(cwd), env=env)
    if r.returncode != 0:
        raise SystemExit(f"[reproduce] FAILED at '{label}' (exit={r.returncode})")


def build_portable_index(tmp_dir: Path, env: dict[str, str]) -> Path:
    """Convert portable events.jsonl -> corpus.jsonl via real events_to_corpus.py and import via importer.py."""
    corpus_out = tmp_dir / "portable-corpus.jsonl"
    run_step("Build portable corpus via events_to_corpus.py", [
        sys.executable, str(BACKEND_DIR / "events_to_corpus.py"),
        "--events", str(FIXTURE_EVENTS),
        "--out", str(corpus_out),
        "--quiet",
    ], BACKEND_DIR, env)
    run_step("Import portable corpus into isolated light store", [
        sys.executable, str(BACKEND_DIR / "importer.py"),
        "--corpus", str(corpus_out),
    ], BACKEND_DIR, env)
    return corpus_out


def build_portable_benchmark(tmp_dir: Path) -> Path:
    """Create a 12-task portable benchmark (10 handoff_brief + 2 git_grounding) on committed fixtures."""
    tasks = [
        {"id": "P01", "family": "handoff_brief", "title": "workbuddy->qoder ProjectQuartz", "params": {"src": "workbuddy", "dst": "qoder", "topic": "ProjectQuartz workspace reminder capture restore", "intent": "Continue ProjectQuartz workspace reminder"}, "expect": {"min_citations": 1}},
        {"id": "P02", "family": "handoff_brief", "title": "zcode->workbuddy ProjectCedar", "params": {"src": "zcode", "dst": "workbuddy", "topic": "ProjectCedar process registration lifecycle cleanup", "intent": "Continue ProjectCedar process monitor"}, "expect": {"min_citations": 1}},
        {"id": "P03", "family": "handoff_brief", "title": "chatgpt->workbuddy ProjectHarbor", "params": {"src": "chatgpt", "dst": "workbuddy", "topic": "ProjectHarbor media subtitles frame notes signing", "intent": "Continue ProjectHarbor media client"}, "expect": {"min_citations": 1}},
        {"id": "P04", "family": "handoff_brief", "title": "qoder->zcode OceanBase seekdb", "params": {"src": "qoder", "dst": "zcode", "topic": "OceanBase seekdb PowerContext handoff bridge", "intent": "Continue OceanBase seekdb bridge"}, "expect": {"min_citations": 1}},
        {"id": "P05", "family": "handoff_brief", "title": "zcode->workbuddy light memory ONNX", "params": {"src": "zcode", "dst": "workbuddy", "topic": "OceanBase seekdb light numpy ONNX memory", "intent": "Verify light backend memory optimization"}, "expect": {"min_citations": 1}},
        {"id": "P06", "family": "handoff_brief", "title": "deepseek->workbuddy console security", "params": {"src": "deepseek", "dst": "workbuddy", "topic": "FastAPI console loopback Bearer security", "intent": "Review local console security"}, "expect": {"min_citations": 1}},
        {"id": "P07", "family": "handoff_brief", "title": "workbuddy->qoder MCP reliability", "params": {"src": "workbuddy", "dst": "qoder", "topic": "MCP handoff bridge JSON-RPC dispatch retry", "intent": "Review MCP reliability hardening"}, "expect": {"min_citations": 1}},
        {"id": "P08", "family": "handoff_brief", "title": "chatgpt->workbuddy Obsidian docs", "params": {"src": "chatgpt", "dst": "workbuddy", "topic": "Obsidian Markdown vault heading citation", "intent": "Continue Obsidian read-only indexing"}, "expect": {"min_citations": 1}},
        {"id": "P09", "family": "handoff_brief", "title": "qoder->workbuddy ProjectQuartz restore", "params": {"src": "qoder", "dst": "workbuddy", "topic": "ProjectQuartz restore multi-monitor validation", "intent": "Verify ProjectQuartz restore edge cases"}, "expect": {"min_citations": 1}},
        {"id": "P10", "family": "handoff_brief", "title": "trae->workbuddy repo evidence collector", "params": {"src": "trae", "dst": "workbuddy", "topic": "Git log DEVLOG repo evidence bounded", "intent": "Review read-only Git repo evidence"}, "expect": {"min_citations": 1}},
        {"id": "P11", "family": "git_grounding", "title": "git+session security bridge repo", "params": {"src": "deepseek", "dst": "workbuddy", "topic": "security bridge Bearer loopback", "intent": "Verify repo security commits", "repo_dirs": ["$REPO_ROOT"]}, "expect": {"min_repo_items": 1}},
        {"id": "P12", "family": "git_grounding", "title": "git+session eval spike repo", "params": {"src": "workbuddy", "dst": "qoder", "topic": "eval benchmark spike recovery", "intent": "Verify eval and spike commits", "repo_dirs": ["$REPO_ROOT"]}, "expect": {"min_repo_items": 1}},
    ]
    out = tmp_dir / "portable_benchmark.json"
    out.write_text(json.dumps({"version": "portable-0.8.0", "tasks": tasks}, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def check_preflight_deps() -> None:
    """Verify required Python packages early with an actionable install message."""
    missing = []
    for mod in ("numpy", "fastapi", "httpx", "pydantic"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        raise SystemExit(
            f"[reproduce] Missing required Python packages: {', '.join(missing)}\n"
            f"Install with: {sys.executable} -m pip install -r {REPO_ROOT / 'requirements.txt'}"
        )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["portable", "local"], default="portable")
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args()

    check_preflight_deps()
    t_start = dt.datetime.now()
    ts = t_start.strftime("%Y%m%d-%H%M%S")
    out_dir = (Path(args.out_dir) if args.out_dir else (EVAL_DIR / "runs" / f"repro-{args.mode}-{ts}")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)

    # Step 1: Unit & contract tests (49+ tests)
    run_step("1/3 Unit & contract tests (backend + eval)", [sys.executable, "-m", "unittest", "test_v076.py", "test_security.py"], BACKEND_DIR, env)
    run_step("1b/3 Eval harness unit tests", [sys.executable, "-m", "unittest", "test_eval_harness.py", "test_spike_10x3.py"], EVAL_DIR, env)

    if args.mode == "portable":
        with tempfile.TemporaryDirectory(prefix="hb-portable-") as td:
            tpath = Path(td)
            p_env = dict(env)
            p_env["MULTI_AI_DATA_DIR"] = str(tpath / "data")
            p_env["MULTI_AI_EVENTS"] = str(FIXTURE_EVENTS)
            p_env["MULTI_AI_STORE"] = "light"
            # Use local ONNX if present, else zero-dependency deterministic hash embeddings
            onnx_model = Path.home() / "multi-ai-data" / "onnx" / "model.int8.onnx"
            if onnx_model.is_file():
                p_env["MULTI_AI_ONNX_DIR"] = str(onnx_model.parent)
                p_env["EMBEDDING_PROVIDER"] = "onnx"
            else:
                p_env["EMBEDDING_PROVIDER"] = "hash"
            build_portable_index(tpath, p_env)
            p_bench = build_portable_benchmark(tpath)

            run_step("2/3 Portable 3-path tokens-vs-success scatter", [
                sys.executable, str(EVAL_DIR / "eval_three_paths.py"),
                "--benchmark", str(p_bench),
                "--run-dir", str(out_dir / "three_paths"),
            ], EVAL_DIR, p_env)

            run_step("3/3 Portable 10x3 deterministic spike recovery matrix", [
                sys.executable, str(EVAL_DIR / "spike_10x3.py"),
                "--benchmark", str(p_bench),
                "--run-dir", str(out_dir / "spike_10x3"),
            ], EVAL_DIR, p_env)

        tp_sum = json.loads((out_dir / "three_paths" / "three_paths_summary.json").read_text(encoding="utf-8"))
        sp_sum = json.loads((out_dir / "spike_10x3" / "spike_summary.json").read_text(encoding="utf-8"))
        elapsed_s = (dt.datetime.now() - t_start).total_seconds()
        print("\n================ PORTABLE REPRO SUMMARY ================")
        print(f"OutDir: {out_dir}")
        print(f"Elapsed: {elapsed_s:.1f}s | Embedding: {p_env['EMBEDDING_PROVIDER']} | Tokenizer: {tp_sum['meta']['tokenizer']}")
        print(f"Spike Determinism : {sp_sum['determinism']['matched_cells']}/{sp_sum['determinism']['total_cells']} ({sp_sum['determinism']['reproducibility_rate']*100:.1f}%)")
        print(f"Spike Raw->Guarded: {sp_sum['raw_v076']['recovery_rate']*100:.1f}% ({sp_sum['raw_v076']['crashed']} crashes) -> {sp_sum['guarded_policy']['recovery_rate']*100:.1f}% ({sp_sum['guarded_policy']['crashed']} crashes)")
        for pn in ("single_heavy", "small_first_routing", "cached_routing", "small_only"):
            b = tp_sum["paths"][pn]
            print(f"3-Path {pn:20s}: success={b['passed']}/{b['tasks']} ({b['success_rate']*100:.1f}%), mean_tokens={b['mean_tokens_per_task']:.0f} ({b['token_savings_vs_heavy']*100:+.1f}% vs heavy)")
        print("========================================================")
    else:
        run_step("2/3 Local 14-class fault recovery (42 real injections)", [
            sys.executable, str(EVAL_DIR / "eval_14class_recovery.py"),
            "--run-dir", str(out_dir / "recovery_14class"),
        ], EVAL_DIR, env)
        run_step("3/3 Local 3-path tokens-vs-success scatter (120 real runs)", [
            sys.executable, str(EVAL_DIR / "eval_three_paths.py"),
            "--run-dir", str(out_dir / "three_paths"),
        ], EVAL_DIR, env)
        print(f"\n[reproduce] Local reproduction complete: {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
