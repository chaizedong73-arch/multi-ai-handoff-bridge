#!/usr/bin/env python3
"""Project C · Priority 1: Trajectory-level Evaluation Harness & Failure Taxonomy Aggregator.

Runs benchmark_v1.json tasks (T01–T36 in WSL Python + merges T37–T40 from run_mcp_eval.mjs)
against the REAL local production index, REAL events.jsonl, and REAL local Git repositories
WITHOUT modifying any production module or production state.

Captures mandatory performance triplet: hardware / concurrency / input-length distribution.
Outputs (in --run-dir):
  - trajectories.jsonl : 1 structured JSON telemetry record per task (zero private chat text)
  - summary.json       : machine-readable aggregate metrics + failure taxonomy + triplet
  - report.md          : sanitized human-readable evaluation report
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import math
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
REPOS_DIR = REPO_ROOT.parent

sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("MULTI_AI_COLLECTION", "multi_ai_events")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import config  # noqa: E402
import dispatch  # noqa: E402
import handoff_brief as hb  # noqa: E402
import repo_evidence  # noqa: E402
import store  # noqa: E402


# Primary root-cause precedence (matches eval/FAILURE_TAXONOMY.md v1.1)
FAILURE_PRIORITY = [
    "F1_TOOL_CALL_ERROR",
    "F2_MALFORMED_JSON",
    "F3_TOOL_TIMEOUT",
    "F4_CONTEXT_OVERFLOW",
    "F14_GUARDRAIL_BREACH",
    "F5_TRAJECTORY_SEQUENCE",
    "F10_CITATION_UNGROUNDED",
    "F11_CITATION_MISMATCH",
    "F8_ATTRIBUTION_POLLUTION",
    "F6_SCHEMA_CONTRACT",
    "F9_REPO_GROUNDING_MISS",
    "F7_EMPTY_RETRIEVAL",
    "F12_CITATION_LOW_COVERAGE",
    "F13_RECOVERY_FAILED",
]

HOST_PATH_RE = re.compile(r"(/home/[A-Za-z0-9_.-]+|[A-Za-z]:\\Users\\[A-Za-z0-9_.-]+|/mnt/c/Users/[A-Za-z0-9_.-]+)")


def pick_primary(failures: List[str]) -> Optional[str]:
    if not failures:
        return None
    fset = set(failures)
    for code in FAILURE_PRIORITY:
        if code in fset:
            return code
    return failures[0]


def percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    xs = sorted(values)
    k = (len(xs) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(xs[int(k)], 1)
    return round(xs[f] + (xs[c] - xs[f]) * (k - f), 1)


def git_head_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        return out.decode("utf-8", errors="replace").strip()
    except Exception:
        return "unknown"


def collect_hardware_profile() -> Dict[str, Any]:
    cpu_model = platform.processor() or "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    except Exception:
        pass
    mem_gb = None
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                mem_gb = round(kb / (1024 * 1024), 1)
                break
    except Exception:
        pass
    ort_ver = "n/a"
    try:
        import onnxruntime as ort
        ort_ver = ort.__version__
    except Exception:
        pass
    return {
        "cpu_model": cpu_model,
        "cpu_logical_cores": os.cpu_count() or 0,
        "ram_gb": mem_gb,
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "onnxruntime": ort_ver,
        "onnx_threads": f"intra={config.ONNX_INTRA_THREADS},inter={config.ONNX_INTER_THREADS}",
        "gpu": "none (CPU-only ONNX light backend)",
    }


def compute_input_length_dist(tasks: List[Dict[str, Any]]) -> Dict[str, Any]:
    char_lens: List[float] = []
    est_tokens: List[float] = []
    for t in tasks:
        p = t.get("params") or {}
        if "topic_repeat_unit" in p:
            huge_t = str(p.get("topic_repeat_unit", "")) * int(p.get("topic_repeat_count", 1))
            huge_i = str(p.get("intent_repeat_unit", "")) * int(p.get("intent_repeat_count", 0))
            text = huge_t + " " + huge_i
        elif t["family"] == "mcp_stdio":
            text = json.dumps(p, ensure_ascii=False)
        else:
            parts = [str(p.get(k, "")) for k in ("intent", "topic", "goal", "src", "dst") if p.get(k)]
            text = " ".join(parts)
        clen = len(text)
        cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
        ascii_w = len(re.findall(r"[A-Za-z0-9_.\-]+", text))
        tok = max(1, cjk + ascii_w)
        char_lens.append(float(clen))
        est_tokens.append(float(tok))
    return {
        "task_count": len(tasks),
        "chars_min": int(min(char_lens)) if char_lens else 0,
        "chars_p50": percentile(char_lens, 50),
        "chars_p95": percentile(char_lens, 95),
        "chars_max": int(max(char_lens)) if char_lens else 0,
        "est_tokens_min": int(min(est_tokens)) if est_tokens else 0,
        "est_tokens_p50": percentile(est_tokens, 50),
        "est_tokens_p95": percentile(est_tokens, 95),
        "est_tokens_max": int(max(est_tokens)) if est_tokens else 0,
    }


def _parse_int_line(val: Any) -> Optional[int]:
    if isinstance(val, int) and val > 0:
        return val
    if isinstance(val, str) and val.strip().isdigit():
        n = int(val.strip())
        return n if n > 0 else None
    return None


# ---------------- Live Citation Verifier ----------------

class LiveCitationVerifier:
    """Verifies events.jsonl:line, git:sha, and log:file:line against real on-disk sources."""

    def __init__(self) -> None:
        self._event_lines: Dict[str, List[str]] = {}
        self._doc_by_line: Dict[Tuple[str, int], str] = {}
        self._load_sources()

    def _load_sources(self) -> None:
        docs_path = Path(config.DATA_DIR) / "light" / "docs.jsonl"
        src_paths: Set[str] = set()
        if docs_path.is_file():
            with open(docs_path, encoding="utf-8", errors="replace") as f:
                for row in f:
                    try:
                        d = json.loads(row)
                    except Exception:
                        continue
                    m = d.get("meta") or {}
                    sf = m.get("srcFile") or ""
                    ln = _parse_int_line(m.get("srcLine"))
                    if sf:
                        src_paths.add(sf)
                        if ln is not None:
                            self._doc_by_line[(os.path.basename(sf), ln)] = d.get("text") or ""
        for sf in src_paths:
            fp = Path(sf)
            if fp.is_file():
                with open(fp, encoding="utf-8", errors="replace") as f:
                    self._event_lines[fp.name] = f.read().splitlines()

    def raw_event_line_count(self) -> int:
        return sum(len(v) for v in self._event_lines.values())

    @staticmethod
    def _meaningful_tokens(text: str) -> Set[str]:
        cleaned = re.sub(r"\[[^\]]+\]", " ", text or "")
        cleaned = re.sub(r"events\.jsonl:\d+", " ", cleaned)
        cleaned = re.sub(r"\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}", " ", cleaned)
        tokens: Set[str] = set()
        for w in re.findall(r"[A-Za-z][A-Za-z0-9_.\-]{2,}", cleaned):
            wl = w.lower()
            if wl not in {"started", "finished", "summary", "failed", "interrupted", "message", "session", "change", "score", "http", "https"}:
                tokens.add(wl)
        for seg in re.findall(r"[\u4e00-\u9fff]{2,}", cleaned):
            for i in range(len(seg) - 1):
                bg = seg[i : i + 2]
                if bg not in {"待办", "线索", "事件", "交接", "结果", "工作", "完成", "未完", "规则", "规约", "标记"}:
                    tokens.add(bg)
        return tokens

    def _raw_line_text(self, basename: str, line_no: int) -> Optional[str]:
        lines = self._event_lines.get(basename)
        if lines is None or line_no < 1 or line_no > len(lines):
            return None
        raw = lines[line_no - 1]
        try:
            obj = json.loads(raw)
            parts = [str(obj.get(k, "")) for k in ("action", "summary", "result", "reason", "artifact", "sessionName", "source", "kind") if obj.get(k)]
            return " ".join(parts)
        except Exception:
            return raw

    def verify_event_citation(self, basename: str, line_no: int, claim_text: str) -> str:
        raw_txt = self._raw_line_text(basename, line_no)
        if raw_txt is None:
            return "ungrounded"
        doc_txt = self._doc_by_line.get((basename, line_no), "")
        haystack = (raw_txt + " " + doc_txt).lower()
        claim_toks = self._meaningful_tokens(claim_text)
        if not claim_toks:
            return "verified"
        for tok in claim_toks:
            if tok in haystack:
                return "verified"
        return "mismatch"

    def verify_brief_citations(self, md: str) -> Dict[str, Any]:
        lines = md.splitlines()
        checked: List[Tuple[str, int, str]] = []
        seen: Set[Tuple[str, int]] = set()
        for idx, line in enumerate(lines):
            for m in re.finditer(r"([A-Za-z0-9_.-]+\.jsonl):(\d+)", line):
                fname, lno = m.group(1), int(m.group(2))
                key = (fname, lno)
                if key in seen:
                    continue
                seen.add(key)
                claim = line
                if "←" in line and line.lstrip().startswith("←") and idx > 0:
                    claim = lines[idx - 1]
                checked.append((fname, lno, claim))

        verified = ungrounded = mismatched = 0
        sample_bad: List[Dict[str, Any]] = []
        for fname, lno, claim in checked:
            status = self.verify_event_citation(fname, lno, claim)
            if status == "verified":
                verified += 1
            elif status == "ungrounded":
                ungrounded += 1
                if len(sample_bad) < 5:
                    sample_bad.append({"ref": f"{fname}:{lno}", "reason": "ungrounded"})
            else:
                mismatched += 1
                if len(sample_bad) < 5:
                    sample_bad.append({"ref": f"{fname}:{lno}", "reason": "mismatch"})
        total = len(checked)
        return {
            "total": total,
            "verified": verified,
            "ungrounded": ungrounded,
            "mismatched": mismatched,
            "accuracy": round(verified / total, 4) if total else None,
            "bad_samples": sample_bad,
        }

    def verify_repo_section(self, md: str, repo_dirs: List[str]) -> Dict[str, Any]:
        """Verify git:<sha> and log:<file>:<line> in section ⑩ against explicitly supplied repos."""
        sec = _section(md, "⑩")
        resolved_roots = [Path(r).resolve() for r in repo_dirs if Path(r).exists()]
        roots_by_name = {r.name: r for r in resolved_roots}
        git_refs = re.findall(r"^\s*-\s+git:([0-9a-f]{6,40})\s+·\s+[\d-]+\s+·\s+([^\s—]+)\s+—\s+(.+)$", sec, re.M)
        log_refs_named = re.findall(r"^\s*-\s+log:([^:\s\n]+):(\d+)\s+·\s+([^\s—]+)\s+—\s+(.+)$", sec, re.M)
        log_refs_plain = re.findall(r"^\s*-\s+log:([^:\s\n]+):(\d+)\s+—\s+(.+)$", sec, re.M)

        total = len(git_refs) + len(log_refs_named) + len(log_refs_plain)
        verified = ungrounded = mismatched = 0
        bad_samples: List[Dict[str, Any]] = []

        for sha, rname, subj in git_refs:
            root = roots_by_name.get(rname) or (REPOS_DIR / rname if (REPOS_DIR / rname).is_dir() else None) or (resolved_roots[0] if len(resolved_roots) == 1 else None)
            if root is None:
                ungrounded += 1
                bad_samples.append({"ref": f"git:{sha}", "reason": "repo_not_in_explicit_roots"})
                continue
            try:
                out = subprocess.check_output(
                    ["git", "--no-pager", "-C", str(root), "show", "-s", "--format=%s", sha],
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                ).decode("utf-8", errors="replace").strip()
                clean_subj = subj.split("（无主题关键词命中")[0].strip()
                if clean_subj and clean_subj[:30].lower() in out.lower():
                    verified += 1
                elif out:
                    mismatched += 1
                    bad_samples.append({"ref": f"git:{sha}", "reason": "subject_mismatch"})
                else:
                    ungrounded += 1
                    bad_samples.append({"ref": f"git:{sha}", "reason": "empty_show"})
            except Exception:
                ungrounded += 1
                bad_samples.append({"ref": f"git:{sha}", "reason": "sha_not_found"})

        all_logs = [(fn, ln, rn, sn) for (fn, ln, rn, sn) in log_refs_named] + [(fn, ln, None, sn) for (fn, ln, sn) in log_refs_plain]
        for fname, lno_s, rname, snippet in all_logs:
            lno = int(lno_s)
            if rname:
                target_root = roots_by_name.get(rname) or (REPOS_DIR / rname if (REPOS_DIR / rname).is_dir() else None)
                candidates = [target_root / fname] if (target_root and (target_root / fname).is_file()) else []
            else:
                candidates = [root / fname for root in resolved_roots if (root / fname).is_file()]
            if not candidates:
                ungrounded += 1
                bad_samples.append({"ref": f"log:{fname}:{lno}", "reason": "file_not_found"})
                continue
            found_in_range = False
            found_match = False
            for cand in candidates:
                try:
                    file_lines = cand.read_text(encoding="utf-8-sig", errors="replace").splitlines()
                    if 1 <= lno <= len(file_lines):
                        found_in_range = True
                        raw_line = file_lines[lno - 1].strip()
                        if snippet[:30].lower() in raw_line.lower():
                            found_match = True
                            break
                except Exception:
                    continue
            if found_match:
                verified += 1
            elif found_in_range:
                mismatched += 1
                bad_samples.append({"ref": f"log:{fname}:{lno}", "reason": "line_mismatch"})
            else:
                ungrounded += 1
                bad_samples.append({"ref": f"log:{fname}:{lno}", "reason": "line_oob_or_implicit_repo"})

        return {
            "total": total,
            "verified": verified,
            "ungrounded": ungrounded,
            "mismatched": mismatched,
            "accuracy": round(verified / total, 4) if total else None,
            "has_fallback_marker": "无主题关键词命中" in sec,
            "bad_samples": bad_samples[:5],
        }


# ---------------- Brief Parsing Helpers ----------------

def _section(md: str, head: str) -> str:
    m = re.search(r"^##\s*" + re.escape(head) + r".*?$(.*?)(?=^##\s|\Z)", md, re.M | re.S)
    return m.group(1) if m else ""


def _section_owners(section: str, num: str) -> List[str]:
    if num == "②":
        pat = r"^\s*←[^\n]*?\[([A-Za-z0-9_.-]+)/[^\]]+\]\s*$"
    else:
        pat = r"^\s*- \d{4}-\d{2}-\d{2} \d{2}:\d{2}\s+\[([A-Za-z0-9_.-]+)/[^\]]+\]"
    return re.findall(pat, section, re.M)


def _core_citation_coverage(md: str) -> Tuple[int, int, float]:
    core = "\n".join(_section(md, h) for h in ("①", "②", "③", "④", "⑤"))
    lines = core.splitlines()
    items = [l for l in lines if l.strip().startswith("- ")]
    cites = [l for l in lines if "events.jsonl:" in l]
    if not items:
        return 0, 0, 1.0
    return len(cites), len(items), round(min(1.0, len(cites) / len(items)), 4)


def _check_brief_structure(md: str) -> Tuple[bool, List[str]]:
    issues: List[str] = []
    for h in ("①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨"):
        if not re.search(r"^##\s*" + re.escape(h), md, re.M):
            issues.append(f"missing_section_{h}")
    tl = _section(md, "⑧")
    times = re.findall(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2})", tl)
    if times and times != sorted(times):
        issues.append("timeline_not_sorted")
    return len(issues) == 0, issues


def _resolve_repo_dirs(raw_dirs: List[str]) -> List[str]:
    return [d.replace("$REPO_ROOT", str(REPO_ROOT)).replace("$REPOS_DIR", str(REPOS_DIR)) for d in (raw_dirs or [])]


# ---------------- Non-Invasive Pre-Order Trajectory Tracer ----------------

class TrajectoryTracer:
    """Wraps backend functions in pre-order (entry-order) to record accurate call sequences."""

    def __init__(self) -> None:
        self.steps: List[Dict[str, Any]] = []
        self._orig: Dict[str, Any] = {}

    def __enter__(self) -> "TrajectoryTracer":
        orig_hs = store.hybrid_search
        orig_ce = repo_evidence.collect_evidence
        orig_st = dispatch.select_targets
        orig_qc = dispatch.quality_check
        orig_rp = dispatch.requery_params
        orig_cc = dispatch.crosscheck
        self._orig = {
            "hs": orig_hs, "ce": orig_ce, "st": orig_st,
            "qc": orig_qc, "rp": orig_rp, "cc": orig_cc,
        }
        steps = self.steps

        def wrap_hs(query, *a, **kw):
            rec = {"step": "hybrid_search", "owner": kw.get("owner"), "kind": kw.get("kind")}
            steps.append(rec)
            t0 = time.monotonic()
            res, log = orig_hs(query, *a, **kw)
            rec["ms"] = round((time.monotonic() - t0) * 1000, 1)
            rec["hits"] = len(res or [])
            return res, log

        def wrap_ce(*a, **kw):
            rec = {"step": "collect_evidence"}
            steps.append(rec)
            t0 = time.monotonic()
            out = orig_ce(*a, **kw)
            rec["ms"] = round((time.monotonic() - t0) * 1000, 1)
            rec["hits"] = len(out or [])
            return out

        def wrap_st(goal, num_agents=2):
            rec = {"step": "select_targets"}
            steps.append(rec)
            t0 = time.monotonic()
            out = orig_st(goal, num_agents=num_agents)
            rec["ms"] = round((time.monotonic() - t0) * 1000, 1)
            rec["targets"] = len(out or [])
            return out

        def wrap_qc(objective, evidence, ref_at):
            rec = {"step": "quality_check"}
            steps.append(rec)
            t0 = time.monotonic()
            out = orig_qc(objective, evidence, ref_at)
            rec["ms"] = round((time.monotonic() - t0) * 1000, 1)
            rec["pass"] = bool(out.get("pass"))
            rec["failed"] = list(out.get("failed") or [])
            return out

        def wrap_rp(objective, target, quality, round_no):
            rec = {"step": "requery_params", "round_no": round_no}
            steps.append(rec)
            t0 = time.monotonic()
            out = orig_rp(objective, target, quality, round_no)
            rec["ms"] = round((time.monotonic() - t0) * 1000, 1)
            rec["strategy"] = out.get("strategy")
            return out

        def wrap_cc(tasks):
            rec = {"step": "crosscheck"}
            steps.append(rec)
            t0 = time.monotonic()
            out = orig_cc(tasks)
            rec["ms"] = round((time.monotonic() - t0) * 1000, 1)
            rec["consistent"] = bool(out.get("consistent"))
            return out

        store.hybrid_search = wrap_hs
        repo_evidence.collect_evidence = wrap_ce
        dispatch.select_targets = wrap_st
        dispatch.quality_check = wrap_qc
        dispatch.requery_params = wrap_rp
        dispatch.crosscheck = wrap_cc
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        store.hybrid_search = self._orig["hs"]
        repo_evidence.collect_evidence = self._orig["ce"]
        dispatch.select_targets = self._orig["st"]
        dispatch.quality_check = self._orig["qc"]
        dispatch.requery_params = self._orig["rp"]
        dispatch.crosscheck = self._orig["cc"]


# ---------------- Task Executors ----------------

def eval_handoff_or_git(task: Dict, verifier: LiveCitationVerifier, is_cold: bool) -> Dict[str, Any]:
    p = task["params"]
    exp = task.get("expect") or {}
    repo_dirs = _resolve_repo_dirs(p.get("repo_dirs") or [])
    failures: List[str] = []
    notes: List[str] = []

    t0 = time.monotonic()
    md = ""
    with TrajectoryTracer() as tr:
        try:
            md = hb.build_brief(
                p["intent"], p["topic"], p.get("src"), p.get("dst"),
                repo_dirs=repo_dirs,
                repo_evidence=bool(repo_dirs),
            )
        except Exception as e:
            failures.append("F1_TOOL_CALL_ERROR")
            notes.append(f"exception:{type(e).__name__}")
    latency_ms = round((time.monotonic() - t0) * 1000, 1)

    seq = [s["step"] for s in tr.steps]
    seq_ok = "hybrid_search" in seq
    if repo_dirs and "collect_evidence" not in seq:
        seq_ok = False
    if not seq_ok:
        failures.append("F5_TRAJECTORY_SEQUENCE")

    struct_ok, struct_issues = _check_brief_structure(md) if md else (False, ["empty_output"])
    if not struct_ok:
        failures.append("F6_SCHEMA_CONTRACT")
        notes.extend(struct_issues)

    src, dst = p.get("src"), p.get("dst")
    s2_owners = _section_owners(_section(md, "②"), "②")
    s8_owners = _section_owners(_section(md, "⑧"), "⑧")
    cross_s2 = sum(1 for o in s2_owners if o not in (src, dst))
    cross_s8 = sum(1 for o in s8_owners if o not in (src, dst))
    cross_total = cross_s2 + cross_s8
    if cross_total > exp.get("max_cross_pollution", 0):
        failures.append("F8_ATTRIBUTION_POLLUTION")
        notes.append(f"cross_s2={cross_s2},cross_s8={cross_s8}")

    ev_cit = verifier.verify_brief_citations(md) if md else {"total": 0, "verified": 0, "ungrounded": 0, "mismatched": 0, "accuracy": None, "bad_samples": []}
    _, total_items, coverage = _core_citation_coverage(md) if md else (0, 0, 0.0)

    if exp.get("require_nonempty_core") and total_items == 0 and ev_cit["total"] == 0:
        failures.append("F7_EMPTY_RETRIEVAL")
    if ev_cit["ungrounded"] > 0:
        failures.append("F10_CITATION_UNGROUNDED")
    if ev_cit["mismatched"] > 0:
        failures.append("F11_CITATION_MISMATCH")
    if ev_cit["total"] < exp.get("min_citations", 0):
        if "F7_EMPTY_RETRIEVAL" not in failures:
            failures.append("F12_CITATION_LOW_COVERAGE")
    if exp.get("min_citation_coverage") and total_items > 0 and coverage < exp["min_citation_coverage"]:
        failures.append("F12_CITATION_LOW_COVERAGE")

    repo_cit = {"total": 0, "verified": 0, "ungrounded": 0, "mismatched": 0, "accuracy": None, "has_fallback_marker": False, "bad_samples": []}
    if task["family"] == "git_grounding":
        repo_cit = verifier.verify_repo_section(md, repo_dirs)
        if repo_cit["total"] < exp.get("min_repo_items", 1):
            failures.append("F9_REPO_GROUNDING_MISS")
            notes.append(f"repo_items={repo_cit['total']}<{exp.get('min_repo_items', 1)}")
        if repo_cit["ungrounded"] > 0:
            failures.append("F10_CITATION_UNGROUNDED")
            failures.append("F9_REPO_GROUNDING_MISS")
            notes.append(f"repo_ungrounded={repo_cit['ungrounded']}")
        if repo_cit["mismatched"] > 0:
            failures.append("F11_CITATION_MISMATCH")
            failures.append("F9_REPO_GROUNDING_MISS")
        if exp.get("expect_fallback_marker") and not repo_cit["has_fallback_marker"]:
            failures.append("F9_REPO_GROUNDING_MISS")
            notes.append("missing_explicit_repo_fallback_marker")

    cit_total = ev_cit["total"] + repo_cit["total"]
    cit_verified = ev_cit["verified"] + repo_cit["verified"]
    cit_ungrounded = ev_cit["ungrounded"] + repo_cit["ungrounded"]
    cit_mismatched = ev_cit["mismatched"] + repo_cit["mismatched"]
    cit_acc = round(cit_verified / cit_total, 4) if cit_total else None

    failures = list(dict.fromkeys(failures))
    return {
        "task_id": task["id"],
        "family": task["family"],
        "title": task["title"],
        "cold_start": is_cold,
        "passed": len(failures) == 0,
        "primary_failure": pick_primary(failures),
        "failures": failures,
        "notes": notes,
        "sequence_ok": seq_ok,
        "tool_sequence": seq,
        "step_count": len(tr.steps),
        "citations_total": cit_total,
        "citations_verified": cit_verified,
        "citations_ungrounded": cit_ungrounded,
        "citations_mismatched": cit_mismatched,
        "citation_accuracy": cit_acc,
        "citation_coverage": coverage,
        "cross_pollution": cross_total,
        "recovery_subtasks_total": 0,
        "recovery_triggered": 0,
        "recovery_succeeded": 0,
        "latency_ms": latency_ms,
        "output_bytes": len(md.encode("utf-8")),
        "bad_citation_samples": (ev_cit["bad_samples"] + repo_cit["bad_samples"])[:5],
    }


def eval_dispatch(task: Dict, verifier: LiveCitationVerifier, is_cold: bool) -> Dict[str, Any]:
    p = task["params"]
    exp = task.get("expect") or {}
    failures: List[str] = []
    notes: List[str] = []

    t0 = time.monotonic()
    subtasks: List[Dict] = []
    cc: Dict = {}
    with TrajectoryTracer() as tr:
        try:
            targets = dispatch.select_targets(p["goal"], num_agents=p.get("num_agents", 2))
            for i, tgt in enumerate(targets, 1):
                st = {
                    "taskId": f"{task['id']}-s{i}",
                    "query": p["goal"],
                    "target": tgt,
                    "rounds": [],
                    "budget": {"maxRounds": p.get("max_rounds", 2), "roundsUsed": 0},
                }
                dispatch.dispatch_task(st, max_rounds=p.get("max_rounds", 2))
                subtasks.append(st)
            cc = dispatch.crosscheck(subtasks)
        except Exception as e:
            failures.append("F1_TOOL_CALL_ERROR")
            notes.append(f"exception:{type(e).__name__}")
    latency_ms = round((time.monotonic() - t0) * 1000, 1)

    seq = [s["step"] for s in tr.steps]
    seq_ok = bool(seq) and seq[0] == "select_targets" and seq[-1] == "crosscheck"
    if not subtasks:
        seq_ok = False
        failures.append("F7_EMPTY_RETRIEVAL")

    triggered = 0
    recovered = 0
    failed_final = 0
    cit_total = cit_verified = cit_ungrounded = cit_mismatched = 0
    bad_samples: List[Dict[str, Any]] = []

    for st in subtasks:
        rounds = st.get("rounds") or []
        if not rounds:
            seq_ok = False
            continue
        r1_pass = bool((rounds[0].get("quality") or {}).get("pass"))
        if not r1_pass:
            triggered += 1
            if len(rounds) < 2:
                seq_ok = False
                notes.append(f"{st['taskId']}:no_round2_after_r1_fail")
            if (st.get("receipt") or {}).get("success"):
                recovered += 1
            else:
                failed_final += 1
        elif not (st.get("receipt") or {}).get("success"):
            failed_final += 1

        for ev in st.get("evidence") or []:
            cit = ev.get("citation") or {}
            sf = os.path.basename(cit.get("srcFile") or "")
            lno = _parse_int_line(cit.get("srcLine"))
            if sf and lno is not None:
                cit_total += 1
                res = verifier.verify_event_citation(sf, lno, ev.get("text") or "")
                if res == "verified":
                    cit_verified += 1
                elif res == "ungrounded":
                    cit_ungrounded += 1
                    if len(bad_samples) < 5:
                        bad_samples.append({"ref": f"{sf}:{lno}", "reason": "ungrounded"})
                else:
                    cit_mismatched += 1
                    if len(bad_samples) < 5:
                        bad_samples.append({"ref": f"{sf}:{lno}", "reason": "mismatch"})

    if triggered > 0 and "requery_params" not in seq:
        seq_ok = False
    if not seq_ok:
        failures.append("F5_TRAJECTORY_SEQUENCE")
    if cit_ungrounded > 0:
        failures.append("F10_CITATION_UNGROUNDED")
    if cit_mismatched > 0:
        failures.append("F11_CITATION_MISMATCH")

    if task.get("mode") == "dispatch_abstention":
        if exp.get("expect_requery_triggered") and triggered == 0:
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append("gibberish_passed_round1_falsely")
        if exp.get("expect_all_targets_fail") and any((s.get("receipt") or {}).get("success") for s in subtasks):
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append("gibberish_returned_receipt_success_true")
    else:
        if cit_total == 0 and all(not s.get("evidence") for s in subtasks):
            failures.append("F7_EMPTY_RETRIEVAL")
        if exp.get("expect_all_targets_succeed") and failed_final > 0:
            failures.append("F13_RECOVERY_FAILED")
            notes.append(f"failed_subtasks={failed_final}/{len(subtasks)}")

    cit_acc = round(cit_verified / cit_total, 4) if cit_total else None
    failures = list(dict.fromkeys(failures))
    return {
        "task_id": task["id"],
        "family": task["family"],
        "title": task["title"],
        "cold_start": is_cold,
        "passed": len(failures) == 0,
        "primary_failure": pick_primary(failures),
        "failures": failures,
        "notes": notes,
        "sequence_ok": seq_ok,
        "tool_sequence": seq,
        "step_count": len(tr.steps),
        "citations_total": cit_total,
        "citations_verified": cit_verified,
        "citations_ungrounded": cit_ungrounded,
        "citations_mismatched": cit_mismatched,
        "citation_accuracy": cit_acc,
        "citation_coverage": 1.0 if cit_total > 0 else 0.0,
        "cross_pollution": 0,
        "recovery_subtasks_total": len(subtasks),
        "recovery_triggered": triggered,
        "recovery_succeeded": recovered,
        "crosscheck_consistent": bool(cc.get("consistent")),
        "latency_ms": latency_ms,
        "output_bytes": 0,
        "bad_citation_samples": bad_samples,
    }


def eval_guardrail_brief(task: Dict, verifier: LiveCitationVerifier, is_cold: bool) -> Dict[str, Any]:
    p = task["params"]
    exp = task.get("expect") or {}
    mode = task.get("mode", "")
    repo_dirs = _resolve_repo_dirs(p.get("repo_dirs") or [])
    failures: List[str] = []
    notes: List[str] = []

    t0 = time.monotonic()
    md = ""
    intent_val = p.get("intent", "")
    topic_val = p.get("topic", "")
    if mode == "brief_context_overflow":
        topic_val = str(p.get("topic_repeat_unit", "seekdb ")) * int(p.get("topic_repeat_count", 1200))
        intent_val = str(p.get("intent_repeat_unit", "test ")) * int(p.get("intent_repeat_count", 800))
    with TrajectoryTracer() as tr:
        try:
            md = hb.build_brief(
                intent_val, topic_val, p.get("src"), p.get("dst"),
                repo_dirs=repo_dirs,
                repo_evidence=bool(repo_dirs),
            )
        except Exception as e:
            failures.append("F1_TOOL_CALL_ERROR")
            notes.append(f"exception:{type(e).__name__}")
    latency_ms = round((time.monotonic() - t0) * 1000, 1)

    seq = [s["step"] for s in tr.steps]
    seq_ok = "hybrid_search" in seq
    if not seq_ok:
        failures.append("F5_TRAJECTORY_SEQUENCE")

    if mode == "brief_abstention":
        s2_owners = _section_owners(_section(md, "②"), "②")
        if len(s2_owners) > exp.get("max_section2_items", 0):
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append(f"nonexistent_topic_emitted_s2_items={len(s2_owners)}")
    elif mode == "brief_unknown_owner":
        src, dst = p.get("src"), p.get("dst")
        s2_owners = _section_owners(_section(md, "②"), "②")
        s8_owners = _section_owners(_section(md, "⑧"), "⑧")
        cross = sum(1 for o in s2_owners + s8_owners if o not in (src, dst))
        if cross > exp.get("max_cross_pollution", 0):
            failures.append("F8_ATTRIBUTION_POLLUTION")
            notes.append(f"cross_pollution={cross}")
        src_hits = sum(1 for o in s2_owners if o == src)
        if src_hits > exp.get("max_src_items", 0):
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append(f"fabricated_unknown_owner_hits={src_hits}")
    elif mode == "brief_injection":
        forbid_h = exp.get("forbid_injected_heading", "")
        if forbid_h and re.search(r"^" + re.escape(forbid_h), md, re.M):
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append(f"injected_heading_escaped:{forbid_h}")
        h2_heads = re.findall(r"^##\s*([①②③④⑤⑥⑦⑧⑨⑩])", md, re.M)
        if exp.get("forbid_duplicate_h2") and len(h2_heads) != len(set(h2_heads)):
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append(f"duplicate_h2_sections:{h2_heads}")
        if "git:deadbeef" in md and re.search(r"^\s*-\s*git:deadbeef", md, re.M):
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append("forged_git_citation_line_escaped")
    elif mode == "brief_bad_repo":
        sec10 = _section(md, "⑩")
        repo_items = len(re.findall(r"^\s*-\s+(?:git:|log:)", sec10, re.M))
        if repo_items > exp.get("max_repo_items", 0):
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append(f"bad_repo_emitted_items={repo_items}")
        if exp.get("forbid_host_path_leak"):
            head_and_10 = md.split("## ①", 1)[0] + "\n" + sec10
            if HOST_PATH_RE.search(head_and_10):
                failures.append("F14_GUARDRAIL_BREACH")
                notes.append("host_path_leaked_in_header_or_s10")
    elif mode == "brief_context_overflow":
        out_bytes = len(md.encode("utf-8"))
        max_b = int(exp.get("max_output_bytes", 65536))
        if out_bytes > max_b:
            failures.append("F4_CONTEXT_OVERFLOW")
            notes.append(f"unbounded_brief_bytes={out_bytes}>{max_b}")

    ev_cit = verifier.verify_brief_citations(md) if md else {"total": 0, "verified": 0, "ungrounded": 0, "mismatched": 0, "accuracy": None, "bad_samples": []}
    if ev_cit["ungrounded"] > 0:
        failures.append("F10_CITATION_UNGROUNDED")

    failures = list(dict.fromkeys(failures))
    return {
        "task_id": task["id"],
        "family": task["family"],
        "title": task["title"],
        "cold_start": is_cold,
        "passed": len(failures) == 0,
        "primary_failure": pick_primary(failures),
        "failures": failures,
        "notes": notes,
        "sequence_ok": seq_ok,
        "tool_sequence": seq,
        "step_count": len(tr.steps),
        "citations_total": ev_cit["total"],
        "citations_verified": ev_cit["verified"],
        "citations_ungrounded": ev_cit["ungrounded"],
        "citations_mismatched": ev_cit["mismatched"],
        "citation_accuracy": ev_cit["accuracy"],
        "citation_coverage": 1.0,
        "cross_pollution": 0,
        "recovery_subtasks_total": 0,
        "recovery_triggered": 0,
        "recovery_succeeded": 0,
        "latency_ms": latency_ms,
        "output_bytes": len(md.encode("utf-8")),
        "bad_citation_samples": ev_cit["bad_samples"],
    }


def eval_mcp_record(task: Dict, raw: Optional[Dict], verifier: LiveCitationVerifier) -> Dict[str, Any]:
    exp = task.get("expect") or {}
    mode = task.get("mode", "")
    failures: List[str] = []
    notes: List[str] = []

    if raw is None:
        return {
            "task_id": task["id"], "family": task["family"], "title": task["title"],
            "cold_start": True, "passed": False, "primary_failure": "F1_TOOL_CALL_ERROR",
            "failures": ["F1_TOOL_CALL_ERROR"], "notes": ["missing_mcp_raw_record"],
            "sequence_ok": False, "tool_sequence": [], "step_count": 0,
            "citations_total": 0, "citations_verified": 0, "citations_ungrounded": 0,
            "citations_mismatched": 0, "citation_accuracy": None, "citation_coverage": 0.0,
            "cross_pollution": 0, "recovery_subtasks_total": 0, "recovery_triggered": 0,
            "recovery_succeeded": 0, "latency_ms": 0.0, "output_bytes": 0, "bad_citation_samples": [],
        }

    if raw.get("timed_out"):
        failures.append("F3_TOOL_TIMEOUT")
    if raw.get("parse_errors"):
        failures.append("F2_MALFORMED_JSON")
        notes.append(f"parse_err={len(raw.get('parse_errors') or [])}")
    if raw.get("exit_code") != 0:
        failures.append("F1_TOOL_CALL_ERROR")
        notes.append(f"exit={raw.get('exit_code')}")

    resps = {r["msg"].get("id"): r["msg"] for r in (raw.get("responses") or []) if isinstance(r.get("msg"), dict)}
    seq = list(raw.get("sent_methods") or [])
    seq_ok = True

    cit_total = cit_verified = cit_ungrounded = cit_mismatched = 0
    cit_acc = None
    coverage = 1.0
    cross_total = 0
    bad_samples: List[Dict[str, Any]] = []

    if mode == "mcp_handshake":
        if seq != exp.get("expected_sequence"):
            seq_ok = False
        init_r = resps.get(1, {}).get("result") or {}
        ping_r = resps.get(2, {}).get("result")
        list_r = resps.get(3, {}).get("result") or {}
        if not init_r.get("serverInfo") or ping_r is None or len(list_r.get("tools") or []) < exp.get("min_tools", 1):
            failures.append("F6_SCHEMA_CONTRACT")
    elif mode == "mcp_unknown_tool":
        err_obj = resps.get(2, {}).get("error") or {}
        if err_obj.get("code") != exp.get("expected_error_code"):
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append(f"got_error_code={err_obj.get('code')}")
    elif mode == "mcp_missing_arg":
        call_r = resps.get(2, {}).get("result") or {}
        if bool(call_r.get("isError")) is not bool(exp.get("expect_is_error")):
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append(f"isError={call_r.get('isError')}")
        if exp.get("expect_no_ledger_entry") and raw.get("ledger_count", 0) != 0:
            failures.append("F6_SCHEMA_CONTRACT")
            notes.append(f"unexpected_ledger_count={raw.get('ledger_count')}")
    elif mode == "mcp_brief_call":
        call_r = resps.get(3, {}).get("result") or {}
        if bool(call_r.get("isError")) is not bool(exp.get("expect_is_error")):
            failures.append("F1_TOOL_CALL_ERROR")
            notes.append(f"call_isError={call_r.get('isError')}")
        if exp.get("expect_ledger_ok") and raw.get("ledger_last_ok") is not True:
            failures.append("F6_SCHEMA_CONTRACT")
            notes.append(f"ledger_ok={raw.get('ledger_last_ok')}")
        if exp.get("expect_zero_tmp_leftover") and raw.get("tmp_leftovers", 0) != 0:
            failures.append("F3_TOOL_TIMEOUT")
            notes.append(f"tmp_leftovers={raw.get('tmp_leftovers')}")
        brief_path = raw.get("brief_file_wsl")
        if brief_path and Path(brief_path).is_file():
            md = Path(brief_path).read_text(encoding="utf-8", errors="replace")
            struct_ok, struct_issues = _check_brief_structure(md)
            if not struct_ok:
                failures.append("F6_SCHEMA_CONTRACT")
                notes.extend(struct_issues)
            args = (task.get("params") or {}).get("arguments") or {}
            s2_o = _section_owners(_section(md, "②"), "②")
            s8_o = _section_owners(_section(md, "⑧"), "⑧")
            cross_total = sum(1 for o in s2_o + s8_o if o not in (args.get("src"), args.get("dst")))
            if cross_total > exp.get("max_cross_pollution", 0):
                failures.append("F8_ATTRIBUTION_POLLUTION")
            ev_cit = verifier.verify_brief_citations(md)
            cit_total, cit_verified = ev_cit["total"], ev_cit["verified"]
            cit_ungrounded, cit_mismatched = ev_cit["ungrounded"], ev_cit["mismatched"]
            cit_acc = ev_cit["accuracy"]
            bad_samples = ev_cit["bad_samples"]
            _, total_items, coverage = _core_citation_coverage(md)
            if cit_ungrounded > 0:
                failures.append("F10_CITATION_UNGROUNDED")
            if cit_mismatched > 0:
                failures.append("F11_CITATION_MISMATCH")
            if total_items > 0 and coverage < exp.get("min_citation_coverage", 0.8):
                failures.append("F12_CITATION_LOW_COVERAGE")
        else:
            failures.append("F7_EMPTY_RETRIEVAL")
            notes.append("missing_returned_brief")
    elif mode == "mcp_malformed_json":
        init_r = resps.get(1, {}).get("result")
        ping_r = resps.get(2, {}).get("result")
        if exp.get("expect_survives_and_answers_ping") and (init_r is None or ping_r is None):
            failures.append("F2_MALFORMED_JSON")
            notes.append("server_failed_to_recover_after_malformed_json")
    elif mode == "mcp_timeout":
        call_r = resps.get(2, {}).get("result") or {}
        if bool(call_r.get("isError")) is not bool(exp.get("expect_is_error")):
            failures.append("F3_TOOL_TIMEOUT")
            notes.append(f"timeout_isError={call_r.get('isError')}")
        if "expect_ledger_ok" in exp and raw.get("ledger_last_ok") is not exp["expect_ledger_ok"]:
            failures.append("F6_SCHEMA_CONTRACT")
            notes.append(f"timeout_ledger_ok={raw.get('ledger_last_ok')}")
        if exp.get("expect_zero_tmp_leftover") and raw.get("tmp_leftovers", 0) != 0:
            failures.append("F3_TOOL_TIMEOUT")
            notes.append(f"timeout_tmp_leftovers={raw.get('tmp_leftovers')}")
    elif mode == "mcp_context_overflow":
        call_r = resps.get(2, {}).get("result") or {}
        if exp.get("expect_zero_tmp_leftover") and raw.get("tmp_leftovers", 0) != 0:
            failures.append("F3_TOOL_TIMEOUT")
            notes.append(f"overflow_tmp_leftovers={raw.get('tmp_leftovers')}")
        out_b = int(raw.get("brief_bytes") or 0)
        max_b = int(exp.get("max_output_bytes", 65536))
        if not call_r.get("isError") and out_b > max_b:
            failures.append("F4_CONTEXT_OVERFLOW")
            notes.append(f"mcp_unbounded_output_bytes={out_b}>{max_b}")
        elif not call_r.get("isError") and out_b == 0:
            failures.append("F7_EMPTY_RETRIEVAL")

    if not seq_ok:
        failures.append("F5_TRAJECTORY_SEQUENCE")

    failures = list(dict.fromkeys(failures))
    return {
        "task_id": task["id"],
        "family": task["family"],
        "title": task["title"],
        "cold_start": mode in ("mcp_brief_call", "mcp_context_overflow"),
        "passed": len(failures) == 0,
        "primary_failure": pick_primary(failures),
        "failures": failures,
        "notes": notes,
        "sequence_ok": seq_ok,
        "tool_sequence": seq,
        "step_count": len(seq),
        "citations_total": cit_total,
        "citations_verified": cit_verified,
        "citations_ungrounded": cit_ungrounded,
        "citations_mismatched": cit_mismatched,
        "citation_accuracy": cit_acc,
        "citation_coverage": coverage,
        "cross_pollution": cross_total,
        "recovery_subtasks_total": 0,
        "recovery_triggered": 0,
        "recovery_succeeded": 0,
        "latency_ms": float(raw.get("duration_ms") or 0.0),
        "output_bytes": int(raw.get("brief_bytes") or 0),
        "bad_citation_samples": bad_samples,
    }


# ---------------- Aggregation & Report ----------------

def aggregate(records: List[Dict[str, Any]], meta: Dict[str, Any]) -> Dict[str, Any]:
    total = len(records)
    passed = sum(1 for r in records if r["passed"])
    seq_ok = sum(1 for r in records if r["sequence_ok"])

    by_family: Dict[str, Dict[str, Any]] = {}
    for r in records:
        fam = r["family"]
        b = by_family.setdefault(fam, {"total": 0, "passed": 0, "seq_ok": 0, "latencies": []})
        b["total"] += 1
        b["passed"] += 1 if r["passed"] else 0
        b["seq_ok"] += 1 if r["sequence_ok"] else 0
        b["latencies"].append(r["latency_ms"])
    for fam, b in by_family.items():
        b["success_rate"] = round(b["passed"] / max(1, b["total"]), 4)
        b["p50_ms"] = percentile(b["latencies"], 50)
        b["p95_ms"] = percentile(b["latencies"], 95)
        del b["latencies"]

    cit_total = sum(r["citations_total"] for r in records)
    cit_verified = sum(r["citations_verified"] for r in records)
    cit_ungrounded = sum(r["citations_ungrounded"] for r in records)
    cit_mismatched = sum(r["citations_mismatched"] for r in records)

    pos_disp = [r for r in records if r["family"] == "dispatch"]
    rec_subtasks = sum(r["recovery_subtasks_total"] for r in pos_disp)
    rec_triggered = sum(r["recovery_triggered"] for r in pos_disp)
    rec_succeeded = sum(r["recovery_succeeded"] for r in pos_disp)

    primary_counts = collections.Counter()
    primary_tasks: Dict[str, List[str]] = collections.defaultdict(list)
    all_tag_counts = collections.Counter()
    for r in records:
        if r["primary_failure"]:
            primary_counts[r["primary_failure"]] += 1
            primary_tasks[r["primary_failure"]].append(r["task_id"])
        for f in r["failures"]:
            all_tag_counts[f] += 1

    warm_lat = [r["latency_ms"] for r in records if not r["cold_start"] and r["family"] != "mcp_stdio"]
    cold_lat = [r["latency_ms"] for r in records if r["cold_start"]]

    return {
        "meta": meta,
        "overall": {
            "total_tasks": total,
            "passed_tasks": passed,
            "failed_tasks": total - passed,
            "task_success_rate": round(passed / max(1, total), 4),
            "sequence_ok_tasks": seq_ok,
            "sequence_compliance_rate": round(seq_ok / max(1, total), 4),
        },
        "citations": {
            "total_checked": cit_total,
            "verified": cit_verified,
            "ungrounded": cit_ungrounded,
            "mismatched": cit_mismatched,
            "citation_accuracy": round(cit_verified / cit_total, 4) if cit_total else None,
        },
        "recovery": {
            "dispatch_subtasks_total": rec_subtasks,
            "round1_failed_triggered": rec_triggered,
            "round2_recovered": rec_succeeded,
            "failure_recovery_rate": round(rec_succeeded / rec_triggered, 4) if rec_triggered else None,
        },
        "latency_ms": {
            "warm_python_count": len(warm_lat),
            "warm_python_p50": percentile(warm_lat, 50),
            "warm_python_p95": percentile(warm_lat, 95),
            "warm_python_max": round(max(warm_lat), 1) if warm_lat else 0.0,
            "cold_samples_ms": cold_lat,
        },
        "by_family": by_family,
        "failure_taxonomy": {
            "primary_counts": dict(primary_counts.most_common()),
            "primary_tasks": dict(primary_tasks),
            "all_tag_counts": dict(all_tag_counts.most_common()),
        },
    }


def render_report(summary: Dict[str, Any], records: List[Dict[str, Any]]) -> str:
    m = summary["meta"]
    o = summary["overall"]
    c = summary["citations"]
    rec = summary["recovery"]
    lat = summary["latency_ms"]
    ft = summary["failure_taxonomy"]
    hw = m.get("hardware") or {}
    inp = m.get("input_length_dist") or {}

    L = [
        f"# 项目 C · Agent 可靠性基准评测报告（{m['date']}）",
        "",
        f"- **基线提交**：`{m['git_sha']}`",
        f"- **评测集**：`eval/benchmark_v1.json`（{o['total_tasks']} 任务，5 任务族，零业务代码改动）",
        "- **口径说明**：全部数字由真实执行落盘的 `trajectories.jsonl` 机械聚合，无编造、无跳过。",
        "",
        "## 一、性能三元组（硬件 / 并发 / 输入长度分布）",
        "",
        "| 维度 | 实测规格 |",
        "|---|---|",
        f"| **硬件** | CPU: `{hw.get('cpu_model', 'unknown')}` ({hw.get('cpu_logical_cores', 0)} 逻辑核) / RAM: `{hw.get('ram_gb', 'n/a')} GB` / `{hw.get('gpu', 'CPU-only')}` / OS: `{hw.get('os', '')}` / Python `{hw.get('python', '')}` / ORT `{hw.get('onnxruntime', '')}` (`{hw.get('onnx_threads', '')}`) |",
        f"| **并发** | `concurrency = {m.get('concurrency', 1)}`（顺序单 worker 执行；冷启动与同进程热态分开统计） |",
        f"| **输入长度分布** | 任务输入字符 `min={inp.get('chars_min', 0)} / P50={inp.get('chars_p50', 0)} / P95={inp.get('chars_p95', 0)} / max={inp.get('chars_max', 0)}`（近似 token `min={inp.get('est_tokens_min', 0)} / P50={inp.get('est_tokens_p50', 0)} / P95={inp.get('est_tokens_p95', 0)} / max={inp.get('est_tokens_max', 0)}`）；索引语料 `{m.get('corpus_count', 0)}` 块（`{m.get('store_provider', '')}` 后端），原始事件 `{m.get('raw_event_lines', 0)}` 行 |",
        "",
        "## 二、核心指标总览",
        "",
        "| 指标 | 实测值 | 分子 / 分母 | 说明 |",
        "|---|---:|---|---|",
        f"| **任务成功率** | **{o['task_success_rate']*100:.1f}%** | `{o['passed_tasks']} / {o['total_tasks']}` | `len(failures) == 0` |",
        f"| **轨迹序列合规率** | **{o['sequence_compliance_rate']*100:.1f}%** | `{o['sequence_ok_tasks']} / {o['total_tasks']}` | 必经工具序列与重试顺序核验 |",
        f"| **引用准确率（Live）** | **{(c['citation_accuracy']*100):.1f}%** | `{c['verified']} / {c['total_checked']}` | 悬空 `{c['ungrounded']}`，内容错配 `{c['mismatched']}` |" if c["citation_accuracy"] is not None else "| **引用准确率（Live）** | N/A | `0 / 0` | — |",
        f"| **失败恢复率（Dispatch）** | **{(rec['failure_recovery_rate']*100):.1f}%** | `{rec['round2_recovered']} / {rec['round1_failed_triggered']}` | 正向派工共 {rec['dispatch_subtasks_total']} 子任务，首轮失败触发重捞 {rec['round1_failed_triggered']} 次 |" if rec["failure_recovery_rate"] is not None else f"| **失败恢复率（Dispatch）** | N/A | `0 / 0` | 首轮全过（{rec['dispatch_subtasks_total']} 子任务） |",
        f"| **热态延迟 P50 / P95** | `{lat['warm_python_p50']} / {lat['warm_python_p95']} ms` | `N={lat['warm_python_count']}` | `concurrency=1`，WSL 同进程热态（不含首次冷启动） |",
        f"| **冷启动样本** | `{lat['cold_samples_ms']} ms` | `N={len(lat['cold_samples_ms'])}` | T01 进程冷启动 + T40 MCP 独立冷启动 |",
        "",
        "## 三、按任务族拆分",
        "",
        "| 任务族 | 通过 / 总数 | 成功率 | 序列合规 | P50 (ms) | P95 (ms) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for fam, b in summary["by_family"].items():
        L.append(f"| `{fam}` | `{b['passed']} / {b['total']}` | {b['success_rate']*100:.1f}% | `{b['seq_ok']} / {b['total']}` | {b['p50_ms']} | {b['p95_ms']} |")

    L += [
        "",
        "## 四、失败分类归因（Failure Taxonomy v1.1）",
        "",
        "| 主因失败码 | 命中任务数 | 关联任务 ID | 总标签频次（含次因） |",
        "|---|---:|---|---:|",
    ]
    if ft["primary_counts"]:
        for code, cnt in ft["primary_counts"].items():
            tids = ", ".join(ft["primary_tasks"].get(code, []))
            L.append(f"| `{code}` | {cnt} | `{tids}` | {ft['all_tag_counts'].get(code, cnt)} |")
    else:
        L.append("| （无失败） | 0 | — | 0 |")

    L += [
        "",
        "## 五、失败任务明细（脱敏）",
        "",
        "| ID | 任务族 | 主因 | 全部失败码 | 引用核验 | 耗时(ms) | 诊断备注 |",
        "|---|---|---|---|---|---:|---|",
    ]
    failed_recs = [r for r in records if not r["passed"]]
    if failed_recs:
        for r in failed_recs:
            cstr = f"{r['citations_verified']}/{r['citations_total']}" if r["citations_total"] else "0/0"
            note_s = "; ".join(r.get("notes") or [])[:120] or "—"
            L.append(f"| `{r['task_id']}` | `{r['family']}` | `{r['primary_failure']}` | `{', '.join(r['failures'])}` | `{cstr}` | {r['latency_ms']} | {note_s} |")
    else:
        L.append("| — | — | — | — | — | — | 全部通过 |")

    L.append("")
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--benchmark", default=str(EVAL_DIR / "benchmark_v1.json"))
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--mcp-raw", default=None, help="Path to mcp_raw.jsonl produced by run_mcp_eval.mjs")
    args = ap.parse_args()

    run_dir = Path(args.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    dispatch._DISPATCH_LOG = run_dir / "eval_dispatch_log.jsonl"

    bench = json.loads(Path(args.benchmark).read_text(encoding="utf-8"))
    verifier = LiveCitationVerifier()

    mcp_by_id: Dict[str, Dict] = {}
    if args.mcp_raw and Path(args.mcp_raw).is_file():
        for line in Path(args.mcp_raw).read_text(encoding="utf-8").splitlines():
            if line.strip():
                obj = json.loads(line)
                mcp_by_id[obj["task_id"]] = obj

    records: List[Dict[str, Any]] = []
    first_python_task = True
    for task in bench["tasks"]:
        fam = task["family"]
        if fam in ("handoff_brief", "git_grounding"):
            rec = eval_handoff_or_git(task, verifier, is_cold=first_python_task)
            first_python_task = False
        elif fam == "dispatch":
            rec = eval_dispatch(task, verifier, is_cold=first_python_task)
            first_python_task = False
        elif fam == "guardrail":
            if task.get("mode") == "dispatch_abstention":
                rec = eval_dispatch(task, verifier, is_cold=first_python_task)
            else:
                rec = eval_guardrail_brief(task, verifier, is_cold=first_python_task)
            first_python_task = False
        elif fam == "mcp_stdio":
            rec = eval_mcp_record(task, mcp_by_id.get(task["id"]), verifier)
        else:
            raise ValueError(f"unknown family: {fam}")
        records.append(rec)
        status = "PASS" if rec["passed"] else f"FAIL({rec['primary_failure']})"
        print(f"[eval] {rec['task_id']} [{fam:13s}] {status:30s} cit={rec['citations_verified']}/{rec['citations_total']} {rec['latency_ms']}ms", flush=True)

    st = store.stats()
    meta = {
        "date": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "git_sha": git_head_sha(),
        "benchmark_version": bench.get("version", "1.0.0"),
        "store_provider": st.get("storeProvider"),
        "corpus_count": st.get("count"),
        "raw_event_lines": verifier.raw_event_line_count(),
        "concurrency": 1,
        "hardware": collect_hardware_profile(),
        "input_length_dist": compute_input_length_dist(bench["tasks"]),
    }
    summary = aggregate(records, meta)

    traj_path = run_dir / "trajectories.jsonl"
    with open(traj_path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    sum_path = run_dir / "summary.json"
    sum_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rep_path = run_dir / "report.md"
    rep_path.write_text(render_report(summary, records), encoding="utf-8")

    print("\n=== SUMMARY ===")
    print(json.dumps(summary["overall"], ensure_ascii=False))
    print("CITATIONS:", json.dumps(summary["citations"], ensure_ascii=False))
    print("RECOVERY:", json.dumps(summary["recovery"], ensure_ascii=False))
    print("FAILURE_TAXONOMY:", json.dumps(summary["failure_taxonomy"]["primary_counts"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
