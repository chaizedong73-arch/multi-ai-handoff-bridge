#!/usr/bin/env python3
"""Synthetic handoff benchmark with deterministic citation-based grading.

CASES describes invented window, process and media projects. Citation IDs are
fixture identifiers, not evidence of measured performance on a private corpus.
Supply matching synthetic events to run_eval_suite.py before comparing scores.
Usage: python eval_brief.py <brief.md> [window|proc|media]
"""
from __future__ import annotations
import re
import sys
from typing import Dict, List, Set

CASES = {
    "window": {
        "intent": "destination continues source's synthetic workspace reminder",
        "topic": "ProjectQuartz workspace reminder restore capture",
        "src": "source", "dst": "destination",
        "MUST_OPEN": {101: "Automatic scene detection remains unimplemented", 102: "Restore validation remains pending"},
        "MUST_FACT": {103: "On-demand capture is available", 104: "Session leak regression passed"},
        "MUST_NOT_LINE": {901: "Unrelated sample catalog", 902: "Unrelated sample weather tool"},
    },
    "proc": {
        "intent": "destination continues source's synthetic process monitor",
        "topic": "ProjectCedar process registration lifecycle cleanup",
        "src": "source", "dst": "destination",
        "MUST_OPEN": {201: "Concurrent registration still needs validation", 202: "Short process ownership remains unresolved"},
        "MUST_FACT": {203: "Register before launch and remove after exit", 204: "Stale process detection passed"},
        "MUST_NOT_LINE": {903: "Unrelated sample editor", 904: "Unrelated sample scheduler"},
    },
    "media": {
        "intent": "destination continues source's synthetic media client",
        "topic": "ProjectHarbor media playback subtitles frame notes signing",
        "src": "source", "dst": "destination",
        "MUST_OPEN": {301: "Concurrent note saving needs a fix", 302: "Playback validation remains pending"},
        "MUST_FACT": {303: "Timestamp notes and subtitles are supported", 304: "Frame extraction pipeline passed"},
        "MUST_NOT_LINE": {905: "Unrelated sample media crawler", 906: "Unrelated sample course importer"},
    },
}

# ⑥ 路径噪声模式：目录树半截碎片（单段 /name.ext，无盘符无多级）
_BAD_PATH_RE = re.compile(r"^/[^/]+?\.[A-Za-z0-9]{1,6}$")
# URL 尾巴带中文/全角标点 = 过度捕获
_URL_CJK_RE = re.compile(r"[\u4e00-\u9fff（），。、]")

WEIGHTS = {"open_recall": 34, "fact_recall": 26, "no_noise": 20, "path_clean": 12, "struct": 8}


def _cited_lines(section_text: str) -> Set[int]:
    return {int(x) for x in re.findall(r"events\.jsonl:(\d+)", section_text)}


def _all_lines(md: str) -> Set[int]:
    return _cited_lines(md)


def _section(md: str, head: str) -> str:
    """抽取以 '## <head>' 开头到下一个 '## ' 之间的文本。"""
    m = re.search(r"^##\s*" + re.escape(head) + r".*?$(.*?)(?=^##\s|\Z)", md, re.M | re.S)
    return m.group(1) if m else ""


def _paths_urls(md: str):
    sec = _section(md, "⑥")
    paths = re.findall(r"^\s*-\s*`([^`]+)`", sec, re.M)
    urls = re.findall(r"^\s*-\s*(https?://\S+)", sec, re.M)
    return paths, urls


def grade(md: str, case: Dict) -> Dict:
    MUST_OPEN = case["MUST_OPEN"]; MUST_FACT = case["MUST_FACT"]; MUST_NOT_LINE = case["MUST_NOT_LINE"]
    lines = _all_lines(md)
    open_sec = _section(md, "④")
    open_lines = _cited_lines(open_sec)

    hit_open = {ln for ln in MUST_OPEN if ln in open_lines}
    miss_open = {ln: MUST_OPEN[ln] for ln in MUST_OPEN if ln not in open_lines}
    s_open = len(hit_open) / max(1, len(MUST_OPEN))

    hit_fact = {ln for ln in MUST_FACT if ln in lines}
    miss_fact = {ln: MUST_FACT[ln] for ln in MUST_FACT if ln not in lines}
    s_fact = len(hit_fact) / max(1, len(MUST_FACT))

    bad_lines = {ln: MUST_NOT_LINE[ln] for ln in MUST_NOT_LINE if ln in lines}
    s_noise = 1.0 - (len(bad_lines) / max(1, len(MUST_NOT_LINE)))

    paths, urls = _paths_urls(md)
    bad_paths = [p for p in paths if _BAD_PATH_RE.match(p)]
    bad_urls = [u for u in urls if _URL_CJK_RE.search(u)]
    tot_pu = max(1, len(paths) + len(urls))
    s_path = 1.0 - ((len(bad_paths) + len(bad_urls)) / tot_pu)

    struct_ok = 0; struct_tot = 3
    if re.search(r"\(线索词:|\(规约标记:|interrupted/failed", open_sec):
        struct_ok += 1
    tl = _section(md, "⑧")
    times = re.findall(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2})", tl)
    if times and times == sorted(times):
        struct_ok += 1
    core = "".join(_section(md, h) for h in ("①", "②", "③", "④", "⑤"))
    core_lines = core.splitlines()
    items = [l for l in core_lines if l.strip().startswith("- ")]
    cites = [l for l in core_lines if "events.jsonl:" in l]
    if items and len(cites) / len(items) >= 0.8:
        struct_ok += 1
    s_struct = struct_ok / struct_tot

    total = 100 * (
        WEIGHTS["open_recall"] * s_open + WEIGHTS["fact_recall"] * s_fact
        + WEIGHTS["no_noise"] * s_noise + WEIGHTS["path_clean"] * s_path
        + WEIGHTS["struct"] * s_struct
    ) / sum(WEIGHTS.values())

    return {
        "total": round(total, 1),
        "s_open": round(s_open, 3), "hit_open": sorted(hit_open), "miss_open": miss_open,
        "s_fact": round(s_fact, 3), "hit_fact": sorted(hit_fact), "miss_fact": miss_fact,
        "s_noise": round(s_noise, 3), "bad_lines": bad_lines,
        "s_path": round(s_path, 3), "bad_paths": bad_paths, "bad_urls": bad_urls,
        "n_paths": len(paths), "n_urls": len(urls),
        "s_struct": round(s_struct, 3), "struct_ok": struct_ok,
    }


def render(path: str, g: Dict, case: Dict) -> str:
    MUST_OPEN = case["MUST_OPEN"]; MUST_FACT = case["MUST_FACT"]
    out = []
    out.append("====== 交接简报评分卡  (%s) ======" % path)
    out.append("总分: %.1f / 100" % g["total"])
    out.append("")
    out.append("[④未完成项召回] 权重%d  得分率%.0f%%  命中%d/%d" % (
        WEIGHTS["open_recall"], g["s_open"] * 100, len(g["hit_open"]), len(MUST_OPEN)))
    out.append("  命中行号: %s" % g["hit_open"])
    if g["miss_open"]:
        out.append("  漏掉(must-have):")
        for ln, d in sorted(g["miss_open"].items()):
            out.append("    :%d  %s" % (ln, d))
    out.append("")
    out.append("[关键事实召回] 权重%d  得分率%.0f%%  命中%d/%d" % (
        WEIGHTS["fact_recall"], g["s_fact"] * 100, len(g["hit_fact"]), len(MUST_FACT)))
    if g["miss_fact"]:
        out.append("  漏掉:")
        for ln, d in sorted(g["miss_fact"].items()):
            out.append("    :%d  %s" % (ln, d))
    out.append("")
    out.append("[无噪声] 权重%d  得分率%.0f%%" % (WEIGHTS["no_noise"], g["s_noise"] * 100))
    if g["bad_lines"]:
        for ln, d in sorted(g["bad_lines"].items()):
            out.append("    混入噪声 :%d  %s" % (ln, d))
    else:
        out.append("    干净，无跨项目噪声")
    out.append("")
    out.append("[路径/URL干净] 权重%d  得分率%.0f%%  (路径%d URL%d)" % (
        WEIGHTS["path_clean"], g["s_path"] * 100, g["n_paths"], g["n_urls"]))
    if g["bad_paths"]:
        out.append("    碎片路径: %s" % g["bad_paths"])
    if g["bad_urls"]:
        out.append("    URL带中文尾: %s" % [u[:50] for u in g["bad_urls"]])
    out.append("")
    out.append("[结构] 权重%d  得分率%.0f%%  (%d/3: ④可审计/⑧时间有序/出处覆盖≥80%%)" % (
        WEIGHTS["struct"], g["s_struct"] * 100, g["struct_ok"]))
    return "\n".join(out)


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "_handoff_brief2.md"
    case_name = sys.argv[2] if len(sys.argv) > 2 else "window"
    case = CASES[case_name]
    with open(path, encoding="utf-8") as f:
        md = f.read()
    g = grade(md, case)
    txt = render(path, g, case)
    with open("_eval_report.txt", "w", encoding="utf-8") as f:
        f.write(txt + "\n")
    print(txt.encode("ascii", "replace").decode())


if __name__ == "__main__":
    main()
