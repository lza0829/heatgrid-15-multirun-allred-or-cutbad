"""
热格控制面：只回 title/summary/lines/table/report/ok，禁止把原始结构包甩给页面。
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from harness import suite


class BatchRunReq(BaseModel):
    fixture: str | None = None
    mode: str | None = None


class BatchPolicyReq(BaseModel):
    mode: str | None = None
    fixture: str | None = None

app = FastAPI(title="热格", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def ui_only(payload: dict) -> dict:
    out: dict[str, Any] = {
        "title": payload.get("title") or "",
        "summary": payload.get("summary") or "",
        "lines": list(payload.get("lines") or []),
    }
    if payload.get("table") is not None:
        out["table"] = payload["table"]
    if payload.get("batch_table") is not None:
        out["batch_table"] = payload["batch_table"]
    if payload.get("report"):
        out["report"] = payload["report"]
    if "ok" in payload:
        out["ok"] = bool(payload["ok"])
    # 批跑听边可展示字段
    for key in ("mode", "mode_axis", "effective_passed", "fixture"):
        if key in payload:
            out[key] = payload[key]
    return out


@app.get("/api/health")
def health():
    return ui_only(
        {
            "title": "健康",
            "summary": "热格控制面可用",
            "lines": ["二维热传导格网观测就绪"],
            "ok": True,
        }
    )


@app.get("/api/grid")
def api_grid():
    return ui_only(suite.catalog_view())


@app.post("/api/profile")
def api_profile():
    return ui_only(suite.run_solve())


@app.get("/api/error")
def api_error():
    return ui_only(suite.error_view())


@app.get("/api/boundary")
def api_boundary():
    return ui_only(suite.boundary_view())


@app.get("/api/sources")
def api_sources():
    return ui_only(suite.sources_view())


@app.post("/api/memory")
def api_memory():
    return ui_only(suite.asan_view())


@app.post("/api/suite")
def api_suite():
    return ui_only(suite.suite_view())


@app.post("/api/dual")
def api_dual():
    return ui_only(suite.dual_slot_view())


@app.post("/api/batch")
def api_batch(req: BatchRunReq | None = None):
    req = req or BatchRunReq()
    return ui_only(suite.batch_fields_view(fixture=req.fixture, mode=req.mode))


@app.get("/api/batch/policy")
def api_batch_policy_get():
    return ui_only(suite.batch_policy_view())


@app.post("/api/batch/policy")
def api_batch_policy(req: BatchPolicyReq | None = None):
    req = req or BatchPolicyReq()
    return ui_only(suite.batch_policy_view(mode=req.mode, fixture=req.fixture))


@app.get("/api/guide")
def api_guide():
    return ui_only(suite.guide_view())
