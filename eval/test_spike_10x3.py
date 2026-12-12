"""Portable unit tests for Project C 48h Spike 10x3 harness (no model or private corpus needed)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))

import spike_10x3 as sp  # noqa: E402


class Spike10x3Tests(unittest.TestCase):
    def test_guarded_sanitize_dedup_and_cap(self):
        topic, intent, trunc = sp._guarded_sanitize_and_budget("seekdb " * 500, "line1\n## ② fake")
        self.assertEqual(topic, "seekdb")
        self.assertNotIn("\n", intent)
        self.assertNotIn("##", intent)
        self.assertFalse(trunc)

        long_uniq = " ".join(f"tok{i}" for i in range(400))
        t2, _, trunc2 = sp._guarded_sanitize_and_budget(long_uniq, "ok")
        self.assertTrue(trunc2)
        self.assertLessEqual(len(t2), 512)

    def test_determinism_checker(self):
        p1 = [
            {"task_id": "T01", "fault_class": "tool_timeout", "recovered": True, "primary_failure": None, "crashed": False},
            {"task_id": "T02", "fault_class": "malformed_json", "recovered": False, "primary_failure": "F2_MALFORMED_JSON", "crashed": False},
        ]
        res = sp.check_determinism(p1, list(p1))
        self.assertEqual(res["reproducibility_rate"], 1.0)
        self.assertEqual(res["mismatches"], [])

    def test_summarize_and_svg_generation(self):
        recs = []
        for i in range(10):
            tid = f"T{i+1:02d}"
            for fc in sp.FAULT_CLASSES:
                rec_ok = i < 4
                recs.append({
                    "task_id": tid, "task_title": tid, "fault_class": fc,
                    "tier": sp.TIER_BY_INDEX[i], "scenario": "s", "policy": "guarded_policy",
                    "crashed": i >= 8, "crash_type": "TimeoutError" if i >= 8 else None,
                    "recovered": rec_ok, "safe_fail_closed": (4 <= i < 8),
                    "primary_failure": None if rec_ok else "F3_TOOL_TIMEOUT",
                    "failures": [] if rec_ok else ["F3_TOOL_TIMEOUT"],
                    "citations_verified": 1 if rec_ok else 0, "citations_total": 1 if rec_ok else 0,
                    "citations_ungrounded": 0, "topic_kw_hits": 1, "output_bytes": 500,
                    "input_chars": 100, "latency_ms": 120.0, "diag": {},
                })
        s = sp.summarize_policy(recs)
        self.assertEqual(s["total_cells"], 30)
        self.assertAlmostEqual(s["recovery_rate"], 0.4)
        summary = {
            "meta": {"date": "2026-12-12", "git_sha": "abc", "concurrency": 1, "store_provider": "light",
                     "corpus_count": 100, "raw_event_lines": 1000,
                     "hardware": {"cpu_model": "TestCPU", "cpu_logical_cores": 8, "ram_gb": 16, "onnxruntime": "1.0", "onnx_threads": "1", "python": "3.14"},
                     "input_length_dist": {"cells": 30, "chars_min": 10, "chars_p50": 100, "chars_p95": 500, "chars_max": 1000}},
            "raw_v076": s, "guarded_policy": s,
            "determinism": {"matched_cells": 30, "total_cells": 30, "reproducibility_rate": 1.0, "mismatches": []},
            "kill_check": {"determinism_ok": True, "discrimination_ok": True, "verdict": "CONTINUE", "reason": "ok"},
        }
        svg = sp.render_svg_onepage(summary, recs, recs)
        self.assertIn("<svg", svg)
        self.assertIn("10×3 Recovery Matrix", svg)
        md = sp.render_markdown_report(summary, recs, recs)
        self.assertIn("`T01` (L1)", md)


if __name__ == "__main__":
    unittest.main()
