"""多AI协同 v2 — FastAPI 入口。

三层职责：
- seekdb（store.py）：跨 agent 语料的三路混合检索 + 按文件反查，带 file:line 引用。
- PowerContext（pc.py）：跨 agent 共享记忆（L1 状态层）+ 原生交接（L2 交接层）。
- dispatch.py：父进程派工闭环（拆任务→捞证据→判质量→换策略重捞→交叉核验→整合交接）。

无 Key 全流程可用；seekdb / PowerContext 未就绪时相关接口优雅降级（返回 reason，不白屏），
前端据此进入演示模式。启动时后台预热 pyseekdb（首查需载入模型，约 20-30s），避免首个请求卡死。
"""

from __future__ import annotations

import json
import hmac
import html
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import bridge_api  # 先于 config：桥内 setdefault 生产集合 env（multi_ai_events）
import config
import pc

app = FastAPI(title="多AI协同 v2 · 交接桥控制台", version="2.1.0")

_LOOPBACK = re.compile(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::([0-9]{1,5}))?", re.I)


def _local_authority(value: str) -> bool:
    match = _LOOPBACK.fullmatch(value)
    return bool(match and (match[1] is None or 0 < int(match[1]) <= 65535))


def _local_origin(value: str) -> bool:
    try:
        url = urlsplit(value)
        return (url.scheme in ("http", "https") and _local_authority(url.netloc)
                and not url.path and not url.query and not url.fragment)
    except ValueError:
        return False


def _allowed_origins() -> List[str]:
    port = int(os.environ.get("BRIDGE_PORT", "8765"))
    if not 0 < port <= 65535:
        raise ValueError("invalid_bridge_port")
    origins = [f"http://{host}:{port}" for host in ("127.0.0.1", "localhost", "[::1]")]
    for value in os.environ.get("BRIDGE_ALLOWED_ORIGINS", "").split(","):
        value = value.strip()
        if _local_origin(value) and value not in origins:
            origins.append(value)
    return origins


def _load_api_token() -> str:
    token = os.environ.get("BRIDGE_API_TOKEN", "").strip()
    if token:
        return token
    token = secrets.token_urlsafe(32)
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    # Refuse symlinks on platforms supporting O_NOFOLLOW; restrict before writing.
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(config.DATA_DIR / "bridge-api.token", flags, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        if hasattr(os, "fchmod"):
            os.fchmod(stream.fileno(), 0o600)
        stream.write(token)
    return token


ALLOWED_ORIGINS = _allowed_origins()
API_TOKEN = _load_api_token()

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def local_security(request: Request, call_next):
    headers = request.headers
    hosts = headers.getlist("host")
    if len(hosts) != 1 or not _local_authority(hosts[0]):
        return JSONResponse(status_code=403, content={"error": "forbidden_host"})
    origins = headers.getlist("origin")
    if origins and (len(origins) != 1 or origins[0] not in ALLOWED_ORIGINS):
        return JSONResponse(status_code=403, content={"error": "forbidden_origin"})
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and "referer" in headers:
        try:
            ref = urlsplit(headers["referer"])
            origin = f"{ref.scheme}://{ref.netloc}"
        except ValueError:
            origin = ""
        if len(headers.getlist("referer")) != 1 or origin not in ALLOWED_ORIGINS:
            return JSONResponse(status_code=403, content={"error": "forbidden_referer"})
    path = request.url.path
    if path in {"/", "/index.html"} and headers.get("sec-fetch-site", "").lower() == "cross-site":
        return JSONResponse(status_code=403, content={"error": "cross_site_console"})
    # Cover future API endpoints too. Preflight carries no application data.
    if path.startswith("/api/") and path != "/api/health" and request.method != "OPTIONS":
        auth = headers.get("authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else ""
        if len(headers.getlist("authorization")) != 1 or not hmac.compare_digest(
                token.encode("utf-8"), API_TOKEN.encode("utf-8")):
            return JSONResponse(status_code=401, content={"error": "unauthorized"})
    try:
        return await call_next(request)
    except Exception as error:
        return JSONResponse(status_code=500, content={"error": bridge_api._sanitize_error_message(error)})


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    # Validation details can echo user-supplied filesystem paths.
    return JSONResponse(status_code=422, content={"error": "invalid_request"})

_RETRIEVAL_LOG = config.DATA_DIR / "retrieval_log.jsonl"
_READY = {"seekdb": False, "powercontext": False, "count": 0}


def _log_retrieval(record: Dict) -> None:
    config.ensure_dirs()
    record = {"ts": int(time.time()), **record}
    with open(_RETRIEVAL_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _warmup() -> None:
    """启动预热刻意保持轻量：只探测 PowerContext 可用性。

    重资产（pyseekdb/torch/嵌入模型）不再启动时拉起——由桥控制台「③检索」环节
    显式加载（bridge_api.stage3_load），是否驻留如实展示。避免服务一启动就吃 ~1.3GB。
    """
    try:
        _READY["powercontext"] = pc.is_available()
    except Exception:
        _READY["powercontext"] = False
    print(f"[warmup] light ready={_READY}（seekdb 集合按需显式加载）")


@app.on_event("startup")
def _startup() -> None:
    threading.Thread(target=_warmup, daemon=True).start()


# ---------------- 请求模型 ----------------


class SearchIn(BaseModel):
    query: str
    owner: Optional[str] = None
    kind: Optional[str] = None
    sessionId: Optional[str] = None
    top_k: Optional[int] = None


class FindFileIn(BaseModel):
    path: str
    limit: Optional[int] = None


class MemorySearchIn(BaseModel):
    query: str
    limit: Optional[int] = 10


class DispatchIn(BaseModel):
    goal: str
    num_agents: Optional[int] = 2
    max_rounds: Optional[int] = 2
    mode: Optional[str] = "continue-original-session"


# ---------------- 路由 ----------------


@app.get("/api/health")
def health():
    return {"status": "ok", "auth_required": True}


@app.get("/api/stats")
def stats():
    import store
    if not _READY["seekdb"]:
        try:
            store.stats()
            _READY["seekdb"] = True
        except Exception as e:
            return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e)})
    try:
        st = store.stats()
        st["available"] = True
        return st
    except Exception as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e)})


@app.get("/api/sessions")
def sessions():
    import store
    try:
        return {"available": True, "sessions": store.list_sessions()}
    except Exception as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e), "sessions": []})


@app.post("/api/search")
def search(req: SearchIn):
    import store
    try:
        results, log_record = store.hybrid_search(
            req.query, owner=req.owner, kind=req.kind, sessionId=req.sessionId, top_k=req.top_k)
    except Exception as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e), "results": []})
    _log_retrieval(log_record)
    return {
        "available": True,
        "mode": log_record.get("mode"),
        "results": [
            {
                "id": r["id"], "text": r["text"], "score": r["score"], "signals": r["signals"],
                "meta": r.get("meta"), "citation": r.get("citation"),
            }
            for r in results
        ],
        "engine": "seekdb 向量+关键词+结构化 三路混合（全量重排）",
    }


@app.post("/api/find_file")
def find_file(req: FindFileIn):
    import store
    try:
        return {"available": True, **store.find_by_file(req.path, limit=req.limit or 200)}
    except Exception as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e)})


@app.get("/api/memory/status")
def memory_status():
    avail = _READY.get("powercontext")
    if avail is None:
        try:
            avail = pc.is_available()
            _READY["powercontext"] = avail
        except Exception:
            avail = False
    out = {"available": bool(avail)}
    if avail:
        try:
            out["scope_id"] = pc.ensure_scope()
        except Exception as e:
            out["available"] = False
            out["reason"] = bridge_api._sanitize_error_message(e)
    return out


@app.post("/api/memory/search")
def memory_search(req: MemorySearchIn):
    try:
        return {"available": True, **pc.search(req.query, limit=req.limit or 10, mode="auto")}
    except pc.PowerContextUnavailable as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e), "hits": []})
    except Exception as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e), "hits": []})


@app.get("/api/memory/context")
def memory_context(query: str = "多AI协同 共享记忆 交接 进度"):
    try:
        return {"available": True, **pc.prepare_context(query, max_bytes=4000)}
    except pc.PowerContextUnavailable as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e), "status": "unavailable"})
    except Exception as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e), "status": "unavailable"})


@app.get("/api/handoff")
def handoff():
    """读回当前交接（原生 handoff/continue，latest）+ 证据核验结果。"""
    try:
        r = pc.read_handoff(selection="latest")
        return {"available": True, **r}
    except pc.PowerContextUnavailable as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e)})
    except Exception as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e)})


@app.post("/api/dispatch")
def run_dispatch(req: DispatchIn):
    """跑完整派工闭环。耗时（含检索多轮），前端需给足超时与加载态。"""
    import dispatch
    try:
        rec = dispatch.run_closed_loop(
            req.goal, num_agents=req.num_agents or 2,
            max_rounds=req.max_rounds or 2, mode=req.mode or "continue-original-session")
        return {"available": True, **rec}
    except pc.PowerContextUnavailable as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e)})
    except Exception as e:
        return JSONResponse(status_code=503, content={"available": False, "reason": bridge_api._sanitize_error_message(e)})


# 桥控制台 API（管线四环节检查 + 简报运行器 + 台账/评测/服务生命周期）
app.include_router(bridge_api.router)

# 前端单页（挂在最后，避免覆盖 /api）
_static_dir = Path(__file__).resolve().parent / "static"


@app.get("/", response_class=HTMLResponse)
@app.get("/index.html", response_class=HTMLResponse)
def console():
    document = (_static_dir / "index.html").read_text(encoding="utf-8")
    meta = f'<meta name="bridge-api-token" content="{html.escape(API_TOKEN, quote=True)}">'
    document = document.replace("<!-- bridge-api-token -->", meta, 1)
    return HTMLResponse(document, headers={
        "Cache-Control": "no-store", "X-Frame-Options": "DENY",
        "Content-Security-Policy": "frame-ancestors 'none'",
    })


if _static_dir.exists():
    app.mount("/", StaticFiles(directory=str(_static_dir), html=True), name="static")
