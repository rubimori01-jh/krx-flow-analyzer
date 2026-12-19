"""FastAPI web server for KRX Weekly/Monthly Supply-Demand Sector & Theme Dashboard."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import db, gemini_brief, scheduler

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT_DIR / "static"

app = FastAPI(
    title="국장 주간·월간 수급 분석 대시보드",
    description="매주 토요일 KOSPI·KOSDAQ 외국인·기관·개인 수급을 누적 종합해 섹터·테마 자금 유입을 분석합니다.",
    version="1.0.0",
)

_refresh_lock = threading.Lock()
_refresh_state: dict[str, Any] = {
    "running": False,
    "last_result": None,
    "last_error": None,
}


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "refreshing": _refresh_state["running"]}


@app.get("/api/snapshots")
def get_snapshots() -> dict[str, Any]:
    conn = db.init_db()
    items = db.list_snapshots(conn)
    conn.close()
    return {"snapshots": items}


@app.get("/api/report")
def get_report(snapshot_date: str | None = Query(default=None)) -> JSONResponse:
    conn = db.init_db()
    report = db.load_snapshot(conn, snapshot_date=snapshot_date)
    conn.close()
    if not report:
        raise HTTPException(
            status_code=404,
            detail="저장된 토요일 수급 스냅샷이 없습니다. `python3 -m src.scheduler --run-now`를 실행하거나 갱신 버튼을 눌러주세요.",
        )
    return JSONResponse(content=report)


@app.get("/summary.md", response_class=PlainTextResponse)
def get_gemini_summary(snapshot_date: str | None = Query(default=None)) -> PlainTextResponse:
    conn = db.init_db()
    report = db.load_snapshot(conn, snapshot_date=snapshot_date)
    conn.close()
    if not report:
        raise HTTPException(status_code=404, detail="저장된 수급 스냅샷이 없습니다.")
    md = gemini_brief.render_gemini_markdown(report)
    return PlainTextResponse(content=md, media_type="text/markdown; charset=utf-8")


@app.post("/api/refresh")
def trigger_refresh(max_stocks: int = Query(default=750, ge=50, le=3000)) -> dict[str, Any]:
    if not _refresh_lock.acquire(blocking=False):
        return {"status": "already_running", "message": "이미 수급 데이터 수집이 진행 중입니다."}

    _refresh_state["running"] = True
    _refresh_state["last_error"] = None

    def _worker() -> None:
        try:
            res = scheduler.run_saturday_pipeline(max_stocks=max_stocks, days_to_fetch=30)
            _refresh_state["last_result"] = res
        except Exception as exc:
            _refresh_state["last_error"] = str(exc)
        finally:
            _refresh_state["running"] = False
            _refresh_lock.release()

    threading.Thread(target=_worker, daemon=True).start()
    return {"status": "started", "message": "국장 수급 수집 및 주간/월간 분석을 시작했습니다."}


@app.get("/api/refresh/status")
def get_refresh_status() -> dict[str, Any]:
    return dict(_refresh_state)


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))
