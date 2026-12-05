#!/usr/bin/env python3
"""Read-only multi-agent evaluation; no catchup, import, or PowerContext writes."""
import argparse
import datetime as dt
import json
from pathlib import Path
import re
import resource
import time

import handoff_brief as hb

TOPIC = "OceanBase 大赛 PowerContext seekdb 多AI 交接桥"
INTENT = "接手第六届 OceanBase 数据库大赛，核对参赛项目成果、工程进展和未完成项"


def section_owners(section, num):
    if num == "②":
        pattern = r"^\s*←[^\n]*?\[([A-Za-z0-9_.-]+)/[^\]]+\]\s*$"
    else:
        pattern = r"^\s*- \d{4}-\d{2}-\d{2} \d{2}:\d{2}  \[([A-Za-z0-9_.-]+)/[^\]]+\]"
    return re.findall(pattern, section, re.M)


def repo_item_count(md):
    section = md.split("## ⑩", 1)[1].split("\n## ", 1)[0] if "## ⑩" in md else ""
    return len(re.findall(r"^\s*- (?:git:[0-9a-f]+|log:[^\n]+)", section, re.M))


def measure(repo_dirs=(), cutoff=None):
    cutoff = cutoff or (dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=14)).strftime("%Y-%m-%d")
    rows = []
    for src in ("chatgpt", "zcode", "qoder", "trae"):
        start = time.monotonic()
        md = hb.build_brief(INTENT, TOPIC, src, "antigravity", repo_dirs=repo_dirs)
        row = {"src": src, "seconds": round(time.monotonic()-start, 3),
               "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
        for num, name in (("②","s2"), ("⑧","s8")):
            section = md.split("## "+num)[1].split("\n## ")[0]
            owners = section_owners(section, num)
            cross = sum(o not in (src, "antigravity") for o in owners)
            row[name] = {"total":len(owners), "src_count":owners.count(src),
                         "src_hit_rate":owners.count(src)/max(1,len(owners)),
                         "cross_count":cross, "cross_pollution_rate":cross/max(1,len(owners))}
        # Historical citations in sections 2 and 3, including repeated citations.
        # This measures exposure, not gold-label relevance or corpus-wide recall.
        row["active_window_items"] = sum(d < cutoff for d in re.findall(
            r"events.jsonl:\d+ · (\d{4}-\d\d-\d\d)", md.split("## ②")[1].split("## ④")[0]))
        row["repo_items"] = repo_item_count(md)
        row["window"] = next((line for line in md.splitlines() if "**生效时间窗**" in line), "")
        rows.append(row)
    return {"topic":TOPIC, "intent":INTENT, "historical_cutoff":cutoff,
            "measurement":"sequential warm-process high-water RSS; first case cold, later cases warm; read-only build_brief",
            "cases":rows}


def compare(before, after):
    lines = ["# v0.7.5 vs v0.7.6", "",
             "| src | ② src count / total before → after | ② src rate | ② third-party rate | ⑧ src rate | ⑧ third-party rate | historical citations | repo evidence | seconds | peak KiB |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for a,b in zip(before["cases"], after["cases"]):
        def pct(section,key):
            return f'{a[section][key]:.0%} → {b[section][key]:.0%}'
        lines.append(f'| {a["src"]} | {a["s2"]["src_count"]}/{a["s2"]["total"]} → {b["s2"]["src_count"]}/{b["s2"]["total"]} | '
                     f'{pct("s2","src_hit_rate")} | {pct("s2","cross_pollution_rate")} | {pct("s8","src_hit_rate")} | {pct("s8","cross_pollution_rate")} | '
                     f'{a["active_window_items"]} → {b["active_window_items"]} | {a["repo_items"]} → {b["repo_items"]} | '
                     f'{a["seconds"]} → {b["seconds"]} | {a["peak_kib"]} → {b["peak_kib"]} |')
    lines += ["", "Historical citations count dated citations older than 14 days in sections ②/③, not independently labelled recall.",
              "RSS is process high-water memory (Linux KiB), cumulative across the four sequential requests; the first request is cold and the others warm.",
              "Repository evidence is a separate bounded evidence channel; zero means no repository was found or supplied, not a failed event lookup."]
    return "\n".join(lines)+"\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-dir", action="append", default=[])
    ap.add_argument("--json-out", required=True)
    ap.add_argument("--historical-cutoff", help="YYYY-MM-DD; freeze for before/after reproducibility")
    ap.add_argument("--baseline")
    ap.add_argument("--comparison-out")
    a = ap.parse_args()
    result = measure(a.repo_dir, a.historical_cutoff)
    Path(a.json_out).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    if a.baseline and a.comparison_out:
        Path(a.comparison_out).write_text(compare(json.loads(Path(a.baseline).read_text(encoding="utf-8")),result),encoding="utf-8")


if __name__ == "__main__":
    main()
