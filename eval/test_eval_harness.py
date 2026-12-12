"""Portable unit tests for Project C eval harness (no ONNX model or private corpus required)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))

import run_benchmark as rb  # noqa: E402


class EvalHarnessTests(unittest.TestCase):
    def test_failure_priority_ordering(self):
        self.assertEqual(rb.pick_primary(["F13_RECOVERY_FAILED", "F1_TOOL_CALL_ERROR"]), "F1_TOOL_CALL_ERROR")
        self.assertEqual(rb.pick_primary(["F12_CITATION_LOW_COVERAGE", "F14_GUARDRAIL_BREACH"]), "F14_GUARDRAIL_BREACH")
        self.assertEqual(rb.pick_primary(["F8_ATTRIBUTION_POLLUTION", "F10_CITATION_UNGROUNDED"]), "F10_CITATION_UNGROUNDED")
        self.assertEqual(rb.pick_primary(["F4_CONTEXT_OVERFLOW", "F2_MALFORMED_JSON"]), "F2_MALFORMED_JSON")
        self.assertIsNone(rb.pick_primary([]))

    def test_parse_int_line(self):
        self.assertEqual(rb._parse_int_line("11052"), 11052)
        self.assertEqual(rb._parse_int_line(42), 42)
        self.assertIsNone(rb._parse_int_line("0"))
        self.assertIsNone(rb._parse_int_line(""))
        self.assertIsNone(rb._parse_int_line(None))

    def test_live_citation_verifier_states(self):
        v = object.__new__(rb.LiveCitationVerifier)
        v._event_lines = {
            "events.jsonl": [
                json.dumps({"action": "seekdb index built", "result": "ok 41 tests passed"}),
                json.dumps({"action": "audio whisper transcribe", "result": "done"}),
            ]
        }
        v._doc_by_line = {}
        self.assertEqual(v.verify_event_citation("events.jsonl", 1, "seekdb index built"), "verified")
        self.assertEqual(v.verify_event_citation("events.jsonl", 2, "seekdb index built"), "mismatch")
        self.assertEqual(v.verify_event_citation("events.jsonl", 99, "seekdb"), "ungrounded")
        self.assertEqual(v.verify_event_citation("events.jsonl", 0, "seekdb"), "ungrounded")
        self.assertEqual(v.verify_event_citation("missing.jsonl", 1, "seekdb"), "ungrounded")

    def test_brief_structure_and_timeline_check(self):
        good = "\n".join([
            "# 交接简报",
            "## ① 意图", "- a",
            "## ② 成果", "- b",
            "## ③ 决策", "- c",
            "## ④ 未完成", "- d",
            "## ⑤ 跨端", "- e",
            "## ⑥ 路径", "- f",
            "## ⑦ 会话", "- g",
            "## ⑧ 时间线",
            "  - 2026-11-01 10:00  [a/started] x ← events.jsonl:1",
            "  - 2026-11-02 10:00  [a/finished] y ← events.jsonl:2",
            "## ⑨ 建议", "- h",
        ])
        ok, issues = rb._check_brief_structure(good)
        self.assertTrue(ok, issues)

        bad_tl = good.replace("2026-11-01 10:00", "2026-11-05 10:00")
        ok2, issues2 = rb._check_brief_structure(bad_tl)
        self.assertFalse(ok2)
        self.assertIn("timeline_not_sorted", issues2)

    def test_aggregate_metrics_math(self):
        recs = [
            {
                "task_id": "T01", "family": "handoff_brief", "title": "a", "cold_start": True,
                "passed": True, "primary_failure": None, "failures": [], "notes": [],
                "sequence_ok": True, "tool_sequence": ["hybrid_search"], "step_count": 1,
                "citations_total": 10, "citations_verified": 10, "citations_ungrounded": 0, "citations_mismatched": 0,
                "citation_accuracy": 1.0, "citation_coverage": 1.0, "cross_pollution": 0,
                "recovery_subtasks_total": 0, "recovery_triggered": 0, "recovery_succeeded": 0,
                "latency_ms": 1500.0, "output_bytes": 1000, "bad_citation_samples": [],
            },
            {
                "task_id": "T15", "family": "dispatch", "title": "b", "cold_start": False,
                "passed": False, "primary_failure": "F13_RECOVERY_FAILED", "failures": ["F13_RECOVERY_FAILED"], "notes": [],
                "sequence_ok": True, "tool_sequence": ["select_targets", "crosscheck"], "step_count": 2,
                "citations_total": 4, "citations_verified": 3, "citations_ungrounded": 1, "citations_mismatched": 0,
                "citation_accuracy": 0.75, "citation_coverage": 1.0, "cross_pollution": 0,
                "recovery_subtasks_total": 2, "recovery_triggered": 2, "recovery_succeeded": 1,
                "latency_ms": 200.0, "output_bytes": 0, "bad_citation_samples": [],
            },
        ]
        s = rb.aggregate(recs, {"date": "2026-12-11", "git_sha": "abc", "benchmark_version": "1.0.0", "store_provider": "light", "corpus_count": 100})
        self.assertEqual(s["overall"]["passed_tasks"], 1)
        self.assertEqual(s["overall"]["total_tasks"], 2)
        self.assertAlmostEqual(s["overall"]["task_success_rate"], 0.5)
        self.assertEqual(s["citations"]["verified"], 13)
        self.assertEqual(s["citations"]["total_checked"], 14)
        self.assertAlmostEqual(s["recovery"]["failure_recovery_rate"], 0.5)
        self.assertEqual(s["failure_taxonomy"]["primary_counts"]["F13_RECOVERY_FAILED"], 1)


if __name__ == "__main__":
    unittest.main()
