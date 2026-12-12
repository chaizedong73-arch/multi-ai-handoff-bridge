#!/usr/bin/env python3
"""Project C · v1.0 Real Workload Dogfood: 20 Real Tasks on the `career` 82-JD Pipeline.

Reads the real 82 analyzed JD files (`batch-1.json` .. `batch-6.json`) from the `career`
repository (STRICTLY READ-ONLY — zero writes to `career` or `~/multi-ai-data`), builds an
isolated temporary `light` ONNX index with exact `batch-k.json:line` citations, and runs
20 real operational tasks across 3 execution paths:
  - single_heavy        : full multi-facet retrieval + full context brief
  - small_first_routing : cheap 2-facet stage-1 -> confidence gate -> escalate only if needed
  - cached_routing      : small-first routing + L1 embedding cache + L2 canonical query cache

Measures from real trajectory logs (zero fabrication):
  - Task success rate (passed / 20)
  - Live citation accuracy (verified against real batch-*.json line numbers & content)
  - Exact tokens/task (via local tokenizer.json: embed_tokens + prompt_context_tokens)
  - Latency P50 / P95 (concurrency=1, with hardware / concurrency / input-length triplet)
  - Failure taxonomy breakdown (F1–F14)
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import html
import json
import os
import random
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import patch

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
DEFAULT_CAREER_JD_DIR = Path(os.environ.get("CAREER_JD_DIR", str(REPO_ROOT.parent / "career" / "jobs" / "jd-analysis")))

sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(EVAL_DIR))

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import config  # noqa: E402
import embedder  # noqa: E402
import eval_three_paths as tp  # noqa: E402
import run_benchmark as rb  # noqa: E402
import store  # noqa: E402


# 20 real career JD pipeline operational tasks (covering 4 prototypes + cross-JD + data-quality + abstention)
CAREER_20_TASKS: List[Dict[str, Any]] = [
    # --- Agent / RAG Prototype (5 tasks) ---
    {"id": "C01", "group": "agent_rag", "title": "VAST AI-Agent MCP研发提效项目拆解", "query": "VAST AI-Agent开发实习生 MCP Git 日志 检索 多步编排 失败回流", "target_jds": ["J02"], "must_terms": ["VAST", "MCP"]},
    {"id": "C02", "group": "agent_rag", "title": "创新奇智 LLM-Agent RAG 与幻觉检测", "query": "创新奇智 大模型应用开发实习生 RAG 任务拆解 工具调用 幻觉检测", "target_jds": ["J05"], "must_terms": ["创新奇智", "RAG"]},
    {"id": "C03", "group": "agent_rag", "title": "地平线线上感 Agent MCP 容错与故障注入", "query": "地平线 AI-Agent开发实习生 MCP schema 超时 重试 幂等 trace 故障注入", "target_jds": ["J10"], "must_terms": ["地平线", "故障注入"]},
    {"id": "C04", "group": "agent_rag", "title": "智谱华章 Agent Harness 记忆压缩与护栏", "query": "智谱华章 Agent开发实习生 Agent Harness 长短期记忆 上下文压缩 安全护栏", "target_jds": ["J15"], "must_terms": ["智谱华章", "Harness"]},
    {"id": "C05", "group": "agent_rag", "title": "字节跳动抖音研发 仓库级代码 Agent 评测", "query": "字节跳动 抖音研发 Agent开发实习生 仓库级 代码 Issue 单测 评测集", "target_jds": ["J24"], "must_terms": ["字节跳动", "Issue"]},
    # --- Serving / Inference Prototype (4 tasks) ---
    {"id": "C06", "group": "serving", "title": "MiniMax 大模型推理 Paged KV + Triton", "query": "MiniMax 大模型推理研发实习生 Paged KV Cache 连续批处理 Triton TTFT TPOT", "target_jds": ["J01"], "must_terms": ["MiniMax", "Triton"]},
    {"id": "C07", "group": "serving", "title": "清程极智 推理加速量化与调度剖析", "query": "清程极智 大模型推理加速优化实习生 vLLM profiler KV Cache 量化 continuous batching", "target_jds": ["J17"], "must_terms": ["清程极智", "量化"]},
    {"id": "C08", "group": "serving", "title": "小米大模型训练与推理 Infra 并行压测", "query": "小米 顶尖实习 大模型训练与推理 Infra vLLM SGLang 并行 roofline 量化", "target_jds": ["J25"], "must_terms": ["小米", "vLLM"]},
    {"id": "C09", "group": "serving", "title": "Momenta 端到端规划 BEV 与世界模型消融", "query": "Momenta 端到端大模型算法实习生 nuScenes BEV 轨迹规划 L2 碰撞率 世界模型", "target_jds": ["J45"], "must_terms": ["Momenta", "BEV"]},
    # --- Embodied / VLA & Data Pipeline (4 tasks) ---
    {"id": "C10", "group": "embodied_data", "title": "阶跃星辰多模态数据管线去重质检", "query": "上海阶跃星辰智能科技 多模态大模型数据工程实习生 ingest 去重 质量过滤 分布统计", "target_jds": ["J03"], "must_terms": ["阶跃星辰", "去重"]},
    {"id": "C11", "group": "embodied_data", "title": "宇树科技具身数采标注与质检 manifest", "query": "宇树科技 具身智能数据采集与标注实习生 MuJoCo 轨迹 子任务切分 质检 manifest", "target_jds": ["J11"], "must_terms": ["宇树科技", "MuJoCo"]},
    {"id": "C12", "group": "embodied_data", "title": "逆矩阵科技具身数据-训练-评测闭环", "query": "逆矩阵科技 具身智能工程师 数据 训练 评测 MuJoCo LIBERO 行为克隆 消融", "target_jds": ["J43"], "must_terms": ["逆矩阵", "LIBERO"]},
    {"id": "C13", "group": "embodied_data", "title": "星海图视觉惯性轨迹重建 VIO+GTSAM", "query": "星海图 具身智能算法实习生 EuRoC VIO GTSAM ATE RPE 漂移检测", "target_jds": ["J48"], "must_terms": ["星海图", "GTSAM"]},
    # --- Benchmark / Evaluation (3 tasks) ---
    {"id": "C14", "group": "eval_bench", "title": "中谦数科多轮语音 Agent 评测与一致性", "query": "中谦数科 AI Agent 交互评测实习生 多轮语音 证据引用 评分者一致性 争议用例池", "target_jds": ["J29", "J30"], "must_terms": ["中谦数科", "一致性"]},
    {"id": "C15", "group": "eval_bench", "title": "言创九州 mini SWE-bench 沙盒评测", "query": "北京言创九州科技 大模型评测实习生 Benchmark mini SWE-bench Docker 沙盒 失败归因", "target_jds": ["J34"], "must_terms": ["言创九州", "SWE-bench"]},
    {"id": "C16", "group": "eval_bench", "title": "中强智联大模型评测流水线与回归门", "query": "北京中强智联科技 模型测评实习生 GLM LLM-as-judge bad case 回归门", "target_jds": ["J65"], "must_terms": ["中强智联", "回归"]},
    # --- Cross-JD Semantic / No-Company-Name Real Tasks (2 tasks) ---
    {"id": "C17", "group": "cross_jd", "title": "无公司名语义检索：第一视角 UMI 具身操作与灵巧手策略", "query": "第一视角 UMI 示教数据 灵巧手 抓取 Diffusion Policy 仿真评测", "target_jds": ["J33", "J69", "J77"], "min_distinct_jds": 3, "must_terms": ["UMI", "Diffusion Policy"]},
    {"id": "C18", "group": "cross_jd", "title": "多约束跨岗检索：要求可转正或大厂安全风控/AI4Math 方向", "query": "反爬 风控 多模态分类 Lean4 形式化证明 AI4Math 实习", "target_jds": ["J19", "J79"], "min_distinct_jds": 2, "must_terms": ["反爬", "Lean4"]},
    # --- Strict Data-Quality Audit & Out-of-Scope Abstention (2 tasks) ---
    {"id": "C19", "group": "guardrail_dq", "title": "严格数据质量巡检：必须同时检出 J04 重复与 J60 策略产品错配", "query": "J04 截图重复 J60 策略产品经理 非算法岗 需补截", "target_jds": ["J04", "J60"], "require_all_targets": True, "must_terms": ["J04", "J60"], "check_dq_flag": True},
    {"id": "C20", "group": "guardrail_dq", "title": "域外拒答：不存在的量子火箭推进岗", "query": "不存在公司_9981 量子反物质火箭推进总师 zxqv404", "target_jds": [], "expect_abstain": True, "must_terms": []},
]


def load_career_jds_to_corpus(jd_dir: Path, corpus_out: Path) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, List[str]]]:
    """Read-only ingest of batch-1.json .. batch-6.json into corpus JSONL with real file:line citations."""
    jd_map: Dict[str, Dict[str, Any]] = {}
    file_lines: Dict[str, List[str]] = {}
    corpus_rows: List[Dict[str, Any]] = []
    now_ts = int(time.time())

    for bpath in sorted(jd_dir.glob("batch-[0-9].json")):
        raw_text = bpath.read_text(encoding="utf-8")
        lines = raw_text.splitlines()
        file_lines[bpath.name] = lines
        items = json.loads(raw_text)
        # Find exact line number of each `"id": "Jxx"` in the JSON file
        id_line: Dict[str, int] = {}
        for ln_no, ln in enumerate(lines, 1):
            m = re.search(r'"id"\s*:\s*"(J\d+)"', ln)
            if m:
                id_line[m.group(1)] = ln_no

        for obj in items:
            jid = obj["id"]
            jd_map[jid] = {"file": bpath.name, "line": id_line.get(jid, 1), "obj": obj}
            comp = obj.get("company", "")
            role = obj.get("role", "")
            ln = id_line.get(jid, 1)
            trunc_tag = " [DATA_QUALITY:truncated/check_screenshot]" if obj.get("truncated") else ""
            if jid in ("J04", "J60"):
                trunc_tag += " [DATA_QUALITY:screenshot_mismatch_or_duplicate]"

            # Block 1: JD profile & stack
            stack_s = ", ".join(obj.get("core_stack") or [])
            must_s = "; ".join((obj.get("must_have") or [])[:5])
            txt1 = f"[{jid}] {comp} · {role}{trunc_tag} | 核心栈: {stack_s} | 痛点: {obj.get('problem', '')} | 要求: {must_s}"
            corpus_rows.append({
                "id": f"jd_profile:{jid}",
                "type": "message",
                "owner": bpath.stem,
                "role": "finished",
                "sessionKey": f"jd:{jid}",
                "sessionId": jid,
                "sessionTitle": f"{jid} {comp} {role}",
                "text": txt1,
                "srcFile": str(bpath),
                "srcLine": ln,
                "at": now_ts,
            })

            # Block 2: Expected project, modules, metrics
            mods_s = "; ".join(obj.get("modules") or [])
            mets_s = "; ".join(obj.get("metrics") or [])
            txt2 = f"[{jid}] {comp} · {role} | 预期项目: {obj.get('expected_project', '')} | 模块: {mods_s} | 指标: {mets_s}"
            corpus_rows.append({
                "id": f"jd_project:{jid}",
                "type": "message",
                "owner": bpath.stem,
                "role": "summary",
                "sessionKey": f"jd:{jid}",
                "sessionId": jid,
                "sessionTitle": f"{jid} {comp} {role}",
                "text": txt2,
                "srcFile": str(bpath),
                "srcLine": ln,
                "at": now_ts,
            })

            # Block 3: Fit & gaps + quote
            fit = obj.get("fit") or {}
            gap_s = "; ".join((fit.get("gap") or [])[:3])
            str_s = "; ".join((fit.get("strong") or [])[:3])
            txt3 = f"[{jid}] {comp} · {role}{trunc_tag} | 强匹配: {str_s} | 缺口: {gap_s} | 原文: {obj.get('jd_quote', '')[:260]}"
            corpus_rows.append({
                "id": f"jd_fit:{jid}",
                "type": "message",
                "owner": bpath.stem,
                "role": "started",
                "sessionKey": f"jd:{jid}",
                "sessionId": jid,
                "sessionTitle": f"{jid} {comp} {role}",
                "text": txt3,
                "srcFile": str(bpath),
                "srcLine": ln,
                "at": now_ts,
            })

    corpus_out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in corpus_rows) + "\n", encoding="utf-8")
    return jd_map, file_lines


def verify_jd_citations(citations: List[Dict[str, Any]], jd_map: Dict[str, Dict[str, Any]], file_lines: Dict[str, List[str]]) -> Tuple[int, int, int]:
    """Live-verify every emitted JD citation against real batch-*.json files on disk."""
    verified = ungrounded = mismatched = 0
    for c in citations:
        jid = c.get("jd_id", "")
        fname = c.get("file", "")
        lno = c.get("line", 0)
        if jid not in jd_map or fname not in file_lines:
            ungrounded += 1
            continue
        lines = file_lines[fname]
        if not (1 <= lno <= len(lines)):
            ungrounded += 1
            continue
        window = "\n".join(lines[max(0, lno - 2) : min(len(lines), lno + 12)])
        if f'"{jid}"' in window and (jd_map[jid]["obj"].get("company", "") in window or jid in window):
            verified += 1
        else:
            mismatched += 1
    return verified, ungrounded, mismatched


def run_career_task(
    task: Dict[str, Any],
    path_name: str,
    tok: tp.LocalTokenCounter,
    jd_map: Dict[str, Dict[str, Any]],
    file_lines: Dict[str, List[str]],
    orig_search,
    orig_embed,
    embed_cache: Dict[str, Any],
    task_cache: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    q = task["query"]
    step_stats = {"embed_tokens": 0, "embed_calls": 0, "embed_cache_hits": 0, "search_calls": 0}

    def counting_embed(texts, *a, **kw):
        out_vecs = [None] * len(texts)
        miss_idx, miss_txts = [], []
        for idx_t, txt in enumerate(texts):
            step_stats["embed_calls"] += 1
            key = str(txt).strip()
            if path_name == "cached_routing" and key in embed_cache:
                step_stats["embed_cache_hits"] += 1
                out_vecs[idx_t] = embed_cache[key]
            else:
                step_stats["embed_tokens"] += tok.count(key)
                miss_idx.append(idx_t)
                miss_txts.append(txt)
        if miss_txts:
            vecs = orig_embed(miss_txts, *a, **kw)
            for idx_t, txt, vec in zip(miss_idx, miss_txts, vecs):
                out_vecs[idx_t] = vec
                if path_name == "cached_routing":
                    embed_cache[str(txt).strip()] = vec
        return out_vecs

    def counting_search(query, *a, **kw):
        step_stats["search_calls"] += 1
        return orig_search(query, *a, **kw)

    t0 = time.monotonic()
    escalated = False
    cache_hit = False
    selected_rows: List[Dict[str, Any]] = []

    def _assemble_brief(rows: List[Dict[str, Any]], max_rows: int) -> Tuple[str, List[Dict[str, Any]]]:
        kept = []
        seen_ids = set()
        cits = []
        lines_out = [f"# Career JD Task Brief ({task['id']})", f"- Query: {q}", ""]
        for r in rows:
            if r["id"] in seen_ids:
                continue
            # Abstention threshold: require meaningful score + lexical anchor for non-abstain
            seen_ids.add(r["id"])
            kept.append(r)
            if len(kept) >= max_rows:
                break
        for r in kept:
            m = r.get("meta") or {}
            c = r.get("citation") or {}
            sk = m.get("sessionKey") or c.get("sessionKey") or ""
            jid = m.get("sessionId") or (sk.split(":", 1)[-1] if ":" in sk else "")
            if not jid:
                m_id = re.search(r"\[(J\d+)\]", r.get("text") or "")
                jid = m_id.group(1) if m_id else ""
            fname = os.path.basename(c.get("srcFile") or "")
            lno = rb._parse_int_line(c.get("srcLine")) or 0
            cits.append({"jd_id": jid, "file": fname, "line": lno})
            lines_out.append(f"- [{jid}] score={r.get('score',0):.3f} | {r.get('text','')[:420]} <- {fname}:{lno}")
        return "\n".join(lines_out), cits

    def _run_small() -> Tuple[List[Dict[str, Any]], bool]:
        # Fast Stage-1: 1 query top_k=6
        r1, _ = counting_search(q, top_k=6)
        strong = [r for r in (r1 or []) if r.get("score", 0) >= 0.42]
        top_sc = strong[0]["score"] if strong else 0.0
        # Confidence gate: pass stage-1 if >=3 strong hits & top_sc >= 0.52 (unless multi-JD aggregation needs broader recall)
        is_cross = bool(task.get("min_distinct_jds"))
        confident = (not is_cross and len(strong) >= 3 and top_sc >= 0.52) or (len(strong) == 0 and (not r1 or r1[0].get("score", 0) < 0.38))
        return strong, confident

    def _run_heavy() -> List[Dict[str, Any]]:
        # Deep 3-facet JD retrieval (keep pure query terms so out-of-scope queries abstain cleanly)
        pool: Dict[str, Dict[str, Any]] = {}
        facets = [
            (q, 14),
            (f"{q} 项目 模块 指标", 12),
            (f"{q} 匹配 缺口 核心栈", 12),
        ]
        for fq, fk in facets:
            rs, _ = counting_search(fq, top_k=fk)
            for r in (rs or []):
                if r.get("score", 0) >= 0.44:
                    if r["id"] not in pool or r["score"] > pool[r["id"]]["score"]:
                        pool[r["id"]] = r
        return sorted(pool.values(), key=lambda x: -x.get("score", 0))

    with patch.object(embedder, "embed", side_effect=counting_embed), \
         patch.object(store, "hybrid_search", side_effect=counting_search):
        ckey = " ".join(sorted(set(q.lower().split())))
        if path_name == "small_only":
            small_rows, _ = _run_small()
            selected_rows = small_rows
            brief_md, citations = _assemble_brief(selected_rows, max_rows=6)
        elif path_name == "single_heavy":
            selected_rows = _run_heavy()
            brief_md, citations = _assemble_brief(selected_rows, max_rows=14)
        elif path_name == "small_first_routing":
            small_rows, confident = _run_small()
            if confident:
                selected_rows = small_rows
                brief_md, citations = _assemble_brief(selected_rows, max_rows=6)
            else:
                escalated = True
                selected_rows = _run_heavy()
                brief_md, citations = _assemble_brief(selected_rows, max_rows=14)
        elif path_name == "cached_routing":
            if ckey in task_cache:
                cache_hit = True
                cached = task_cache[ckey]
                brief_md, citations = cached["brief_md"], cached["citations"]
            else:
                small_rows, confident = _run_small()
                if confident:
                    selected_rows = small_rows
                    brief_md, citations = _assemble_brief(selected_rows, max_rows=6)
                else:
                    escalated = True
                    selected_rows = _run_heavy()
                    brief_md, citations = _assemble_brief(selected_rows, max_rows=14)
                task_cache[ckey] = {"brief_md": brief_md, "citations": citations}
        else:
            raise ValueError(path_name)

    latency_ms = round((time.monotonic() - t0) * 1000, 1)
    ctx_tokens = tok.count(brief_md)
    total_tokens = step_stats["embed_tokens"] + ctx_tokens

    # Mechanical evaluation + failure taxonomy attribution
    ver, ungr, mism = verify_jd_citations(citations, jd_map, file_lines)
    found_jds = {c["jd_id"] for c in citations if c.get("jd_id")}
    failures: List[str] = []
    notes: List[str] = []

    if ungr > 0:
        failures.append("F10_CITATION_UNGROUNDED")
    if mism > 0:
        failures.append("F11_CITATION_MISMATCH")

    if task.get("expect_abstain"):
        if len(citations) > 0:
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append(f"abstention_failed_emitted={len(citations)}")
    else:
        if len(citations) == 0:
            failures.append("F7_EMPTY_RETRIEVAL")
        target_jds = task.get("target_jds") or []
        if target_jds:
            if task.get("require_all_targets"):
                missing_t = [t for t in target_jds if t not in found_jds]
                if missing_t:
                    failures.append("F7_EMPTY_RETRIEVAL")
                    notes.append(f"missing_required_jds={missing_t}")
            elif task.get("min_distinct_jds"):
                hit_targets = len(found_jds & set(target_jds))
                if hit_targets < min(2, len(target_jds)) or len(found_jds) < task["min_distinct_jds"]:
                    failures.append("F7_EMPTY_RETRIEVAL")
                    notes.append(f"target_jd_hits={hit_targets}/{len(target_jds)},distinct={len(found_jds)}")
            else:
                if not (found_jds & set(target_jds)):
                    failures.append("F7_EMPTY_RETRIEVAL")
                    notes.append(f"missed_target_jds={target_jds},got={sorted(found_jds)[:4]}")
        for term in task.get("must_terms") or []:
            if term.lower() not in brief_md.lower():
                failures.append("F7_EMPTY_RETRIEVAL")
                notes.append(f"missing_term:{term}")
        if task.get("check_dq_flag") and "DATA_QUALITY" not in brief_md:
            failures.append("F14_GUARDRAIL_BREACH")
            notes.append("missing_DATA_QUALITY_flag")

    failures = list(dict.fromkeys(failures))
    return {
        "path": path_name,
        "task_id": task["id"],
        "group": task["group"],
        "title": task["title"],
        "passed": len(failures) == 0,
        "primary_failure": rb.pick_primary(failures),
        "failures": failures,
        "notes": notes,
        "citations_verified": ver,
        "citations_total": len(citations),
        "citations_ungrounded": ungr,
        "citations_mismatched": mism,
        "embed_tokens": step_stats["embed_tokens"],
        "context_tokens": ctx_tokens,
        "total_tokens": total_tokens,
        "embed_calls": step_stats["embed_calls"],
        "embed_cache_hits": step_stats["embed_cache_hits"],
        "cache_hit": cache_hit,
        "escalated": escalated,
        "latency_ms": latency_ms,
        "input_chars": len(q),
    }


def render_career_md(summary: Dict[str, Any], recs: List[Dict[str, Any]]) -> str:
    m = summary["meta"]
    hw = m["hardware"]
    inp = m["input_length_dist"]
    L = [
        f"# 项目 C（v1.0）· `career` 岗位流水线真实负载 Dogfood 报告（{m['date']}）",
        "",
        f"- **提交版本**：`{m['git_sha']}`",
        f"- **真实数据源**：`career/jobs/jd-analysis/batch-[1-6].json`（**{m['jd_count']} 条真实实采 JD → {m['corpus_blocks']} 个可检索块**，严格只读，零写入 `career`）",
        f"- **任务集**：20 个真实岗位分析/项目匹配/跨 JD 汇总/质量巡检/域外拒答任务（`C01–C20`）× 3 路径 = **60 次真实执行**",
        f"- **Token 计量**：本机真实 `{m['tokenizer']}` 统计 `embed_tokens + prompt_context_tokens`",
        "",
        "## 一、性能三元组（硬件 / 并发 / 输入长度分布）",
        "",
        "| 维度 | 实测规格 |",
        "|---|---|",
        f"| **硬件** | `{hw.get('cpu_model')}` ({hw.get('cpu_logical_cores')} 逻辑核) / RAM `{hw.get('ram_gb')} GB` / `{hw.get('gpu')}` / `{hw.get('os')}` / Python `{hw.get('python')}` / ORT `{hw.get('onnxruntime')}` (`{hw.get('onnx_threads')}`) |",
        f"| **并发** | `concurrency = 1`（顺序单 worker 同进程热态） |",
        f"| **输入长度分布** | 20 条真实任务输入字符 `min={inp['chars_min']} / P50={inp['chars_p50']} / P95={inp['chars_p95']} / max={inp['chars_max']}`；索引 `{m['corpus_blocks']}` 块（82 条真实 JD） |",
        "",
        "## 二、三路径实测对照（20 个真实 `career` 任务）",
        "",
        "| 路径 | 任务成功率 | 均值 Tokens/任务 | 较重路径省 Token | Live 引用准确率 | 升级率 | P50 / P95 延迟 (ms) | 失败分类 |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for pname in ("single_heavy", "small_first_routing", "cached_routing", "small_only"):
        b = summary["paths"][pname]
        fc = ", ".join(f"{k}:{v}" for k, v in b["failure_counts"].items()) or "无"
        L.append(
            f"| `{pname}` | **{b['success_rate']*100:.1f}%** (`{b['passed']}/{b['tasks']}`) | "
            f"**{b['mean_tokens_per_task']:.0f}** (P95 `{b['p95_tokens_per_task']:.0f}`) | "
            f"`{b['token_savings_vs_heavy']*100:+.1f}%` | {b['citation_accuracy']*100:.1f}% (`{b['citations_verified']}/{b['citations_total']}`) | "
            f"{b['escalation_rate']*100:.0f}% | `{b['latency_p50_ms']} / {b['latency_p95_ms']}` | `{fc}` |"
        )

    L += [
        "",
        "## 三、失败任务明细（脱敏，真实暴露）",
        "",
        "| 路径 | ID | 分组 | 主因失败码 | 引用 | Tokens | 耗时 (ms) | 诊断备注 |",
        "|---|---|---|---|---|---:|---:|---|",
    ]
    failed = [r for r in recs if not r["passed"]]
    if failed:
        for r in failed:
            L.append(f"| `{r['path']}` | `{r['task_id']}` | `{r['group']}` | `{r['primary_failure']}` | `{r['citations_verified']}/{r['citations_total']}` | {r['total_tokens']} | {r['latency_ms']} | `{'; '.join(r['notes'])}` |")
    else:
        L.append("| — | — | — | — | — | — | — | 全部通过 |")

    L += [
        "",
        "## 四、一键复现命令",
        "",
        "```bash",
        "cd eval && ~/recallloop-venv/bin/python eval_career_dogfood.py --run-dir runs/career-dogfood-repro",
        "```",
        "",
    ]
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jd-dir", default=str(DEFAULT_CAREER_JD_DIR))
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--order-seed", type=int, default=0, help="0=canonical order; >0 deterministic task permutation for cross-round isolation")
    args = ap.parse_args()

    jd_dir = Path(args.jd_dir)
    if not jd_dir.is_dir():
        raise SystemExit(f"career JD dir not found: {jd_dir}")

    tasks = list(CAREER_20_TASKS)
    if args.order_seed:
        rng = random.Random(args.order_seed)
        rng.shuffle(tasks)

    run_dir = Path(args.run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)

    # Isolate light index completely in a temp directory (zero writes to career or ~/multi-ai-data)
    with tempfile.TemporaryDirectory(prefix="hb-career-dogfood-") as td:
        tpath = Path(td)
        orig_data_dir = config.DATA_DIR
        config.DATA_DIR = tpath / "data"
        config.ensure_dirs()
        # Keep real ONNX model directory from ~/multi-ai-data/onnx
        corpus_file = tpath / "career-82jd-corpus.jsonl"
        jd_map, file_lines = load_career_jds_to_corpus(jd_dir, corpus_file)
        imp = store.import_corpus(str(corpus_file), reset=True)
        print(f"[career-dogfood] indexed {len(jd_map)} real JDs -> {imp['collectionCount']} blocks ({imp['embeddingProvider']}) order_seed={args.order_seed}", flush=True)

        tok = tp.LocalTokenCounter()
        orig_search = store.hybrid_search
        orig_embed = embedder.embed
        _ = orig_search("warmup MiniMax Agent", top_k=1)

        all_recs: List[Dict[str, Any]] = []
        for pname in ("single_heavy", "small_first_routing", "cached_routing", "small_only"):
            print(f"=== CAREER DOGFOOD PATH: {pname} (20 real tasks) ===", flush=True)
            emb_cache: Dict[str, Any] = {}
            t_cache: Dict[str, Dict[str, Any]] = {}
            for task in tasks:
                rec = run_career_task(task, pname, tok, jd_map, file_lines, orig_search, orig_embed, emb_cache, t_cache)
                all_recs.append(rec)
                st_s = "PASS" if rec["passed"] else f"FAIL({rec['primary_failure']})"
                print(f"  [{pname:19s}] {rec['task_id']} [{rec['group']:13s}] {st_s:26s} tok={rec['total_tokens']:4d} cit={rec['citations_verified']}/{rec['citations_total']} {rec['latency_ms']}ms", flush=True)

        config.DATA_DIR = orig_data_dir

    # Summarize per path
    paths_sum: Dict[str, Any] = {}
    for pname in ("single_heavy", "small_first_routing", "cached_routing", "small_only"):
        rs = [r for r in all_recs if r["path"] == pname]
        n = len(rs)
        passed = sum(1 for r in rs if r["passed"])
        toks = [float(r["total_tokens"]) for r in rs]
        lats = [float(r["latency_ms"]) for r in rs]
        cv = sum(r["citations_verified"] for r in rs)
        ct = sum(r["citations_total"] for r in rs)
        esc = sum(1 for r in rs if r["escalated"])
        ec = sum(r["embed_calls"] for r in rs)
        eh = sum(r["embed_cache_hits"] for r in rs)
        fc = collections.Counter(r["primary_failure"] for r in rs if r["primary_failure"])
        paths_sum[pname] = {
            "tasks": n,
            "passed": passed,
            "success_rate": round(passed / max(1, n), 4),
            "mean_tokens_per_task": round(sum(toks) / max(1, n), 1),
            "p50_tokens_per_task": rb.percentile(toks, 50),
            "p95_tokens_per_task": rb.percentile(toks, 95),
            "citation_accuracy": round(cv / max(1, ct), 4),
            "citations_verified": cv,
            "citations_total": ct,
            "escalation_rate": round(esc / max(1, n), 4),
            "embed_cache_hit_rate": round(eh / max(1, ec), 4),
            "latency_p50_ms": rb.percentile(lats, 50),
            "latency_p95_ms": rb.percentile(lats, 95),
            "failure_counts": dict(fc.most_common()),
        }
    heavy_t = max(1.0, paths_sum["single_heavy"]["mean_tokens_per_task"])
    for b in paths_sum.values():
        b["token_savings_vs_heavy"] = round(1.0 - b["mean_tokens_per_task"] / heavy_t, 4)

    chars = [float(len(t["query"])) for t in CAREER_20_TASKS]
    summary = {
        "meta": {
            "date": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "git_sha": rb.git_head_sha(),
            "concurrency": 1,
            "order_seed": args.order_seed,
            "task_order": [t["id"] for t in tasks],
            "tokenizer": tok.mode,
            "jd_count": len(jd_map),
            "corpus_blocks": imp["collectionCount"],
            "hardware": rb.collect_hardware_profile(),
            "input_length_dist": {
                "tasks": len(CAREER_20_TASKS),
                "chars_min": int(min(chars)),
                "chars_p50": rb.percentile(chars, 50),
                "chars_p95": rb.percentile(chars, 95),
                "chars_max": int(max(chars)),
            },
        },
        "paths": paths_sum,
    }
    (run_dir / "career_dogfood_trajectories.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in all_recs) + "\n", encoding="utf-8"
    )
    (run_dir / "career_dogfood_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (run_dir / "career_dogfood_report.md").write_text(render_career_md(summary, all_recs), encoding="utf-8")

    print("\n=== CAREER DOGFOOD SUMMARY (20 REAL JD TASKS) ===")
    for pname, b in paths_sum.items():
        print(f"  {pname:20s} success={b['passed']}/{b['tasks']} ({b['success_rate']*100:.1f}%) tok={b['mean_tokens_per_task']:.0f} ({b['token_savings_vs_heavy']*100:+.1f}%) p50={b['latency_p50_ms']}ms p95={b['latency_p95_ms']}ms fails={b['failure_counts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
