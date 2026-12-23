"""Markup-to-Revit web app.

Run:  .venv\\Scripts\\python -m uvicorn markup_app.app:app --port 8765   (from the repo root)
  or  markup_app\\run.bat
Then open http://127.0.0.1:8765
"""
import asyncio
import contextlib
import json
import pathlib
import time
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import pipeline, vision
from .revit import RevitError, revit

HERE = pathlib.Path(__file__).resolve().parent
RUNS = HERE / "runs"
RUNS.mkdir(exist_ok=True)


@contextlib.asynccontextmanager
async def lifespan(_app):
    await revit.start()
    yield
    await revit.stop()


app = FastAPI(title="Markup to Revit", lifespan=lifespan)
SESSIONS: dict[str, dict] = {}


# ----------------------------------------------------------------- helpers
def _save(s: dict):
    (RUNS / s["id"] / "session.json").write_text(json.dumps(s, indent=1, default=str))


def _load_all():
    for f in RUNS.glob("*/session.json"):
        with contextlib.suppress(Exception):
            s = json.loads(f.read_text())
            if s.get("status") == "analyzing":
                s["status"], s["error"] = "error", "interrupted (server restarted)"
            SESSIONS[s["id"]] = s


_load_all()


def _progress(s: dict, msg: str):
    s.setdefault("log", []).append(f"{time.strftime('%H:%M:%S')}  {msg}")
    _save(s)


async def _analyze(s: dict):
    await pipeline.analyze(RUNS / s["id"], s, lambda m: _progress(s, m))
    _save(s)


def build_steps(s: dict, action: dict) -> tuple[list[dict], list[str]]:
    """Turn one reviewed action into revit_run_actions steps (+ issues that block it)."""
    elements = {e["id"]: e for e in json.loads((RUNS / s["id"] / "elements.json").read_text())}
    return pipeline.build_steps(elements, pipeline.geo_for(s), s.get("level"), action)


# ------------------------------------------------------------------- API
_status = {"pending": False, "active": None}


@app.get("/api/status")
async def status():
    info = {"connected": revit.connected, "error": revit.error, "model": vision.MODEL, "active": _status["active"]}
    if not revit.connected:
        return info
    if _status["pending"]:  # don't stack reads behind a long Revit job
        info["busy"] = "Revit is busy with another job"
        return info
    _status["pending"] = True
    try:
        _status["active"] = info["active"] = await pipeline.active_document()
    except RevitError:
        info["busy"] = "Revit is busy with another job"
    finally:
        _status["pending"] = False
    return info


@app.get("/api/views")
async def views():
    return await pipeline.list_views()


@app.post("/api/sessions")
async def create_session(view: str = Form(...), view_type: str = Form(...), level: str = Form(""),
                         notes: str = Form(""), file: UploadFile = File(...)):
    sid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    folder = RUNS / sid
    folder.mkdir()
    ext = pathlib.Path(file.filename or "markup.png").suffix.lower() or ".png"
    if ext not in (".png", ".jpg", ".jpeg"):
        raise HTTPException(400, "Upload a PNG or JPG screenshot")
    (folder / f"markup{ext}").write_bytes(await file.read())
    s = {"id": sid, "view": view, "view_type": view_type, "level": level or None, "notes": notes,
         "markup_file": f"markup{ext}", "status": "analyzing", "created": time.time(), "log": []}
    SESSIONS[sid] = s
    _save(s)
    asyncio.create_task(_analyze(s))
    return {"id": sid}


@app.get("/api/sessions")
async def list_sessions():
    return [{k: s.get(k) for k in ("id", "view", "status", "created")} for s in
            sorted(SESSIONS.values(), key=lambda s: s["created"], reverse=True)]


@app.get("/api/sessions/{sid}")
async def get_session(sid: str):
    if sid not in SESSIONS:
        raise HTTPException(404)
    return SESSIONS[sid]


@app.get("/api/sessions/{sid}/files/{name}")
async def get_file(sid: str, name: str):
    p = (RUNS / sid / name).resolve()
    if p.parent != (RUNS / sid).resolve() or not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


class Review(BaseModel):
    changes: list[dict]  # [{index, include, action}]


@app.post("/api/sessions/{sid}/preview")
async def preview(sid: str, review: Review):
    s = SESSIONS.get(sid) or {}
    if s.get("status") not in ("ready", "previewed", "applied"):
        raise HTTPException(400, "analysis not ready")
    plan, steps = [], []
    for c in review.changes:
        if not c.get("include"):
            continue
        st, issues = build_steps(s, c["action"])
        plan.append({"index": c["index"], "steps": st, "issues": issues})
        if st and not issues:
            steps.extend(st)
    result, ok = None, False
    if steps:
        try:
            result, ok = await pipeline.send(steps, dry_run=True), True
        except RevitError as e:
            result = str(e)
    s["review"] = review.changes
    s["preview"] = {"plan": plan, "steps": steps, "ok": ok, "result": result, "hash": pipeline.step_hash(steps) if ok else None}
    s["status"] = "previewed"
    _save(s)
    return s["preview"]


class ApplyReq(BaseModel):
    hash: str


@app.post("/api/sessions/{sid}/apply")
async def apply(sid: str, req: ApplyReq):
    s = SESSIONS.get(sid) or {}
    pv = s.get("preview") or {}
    if not pv.get("ok") or pv.get("hash") != req.hash:
        raise HTTPException(409, "Preview the exact changes successfully before applying")
    try:
        results = await pipeline.send(pv["steps"], dry_run=False)
        s["applied"] = {"ok": True, "result": results, "at": time.time()}
        s["status"] = "applied"
    except RevitError as e:
        s["applied"] = {"ok": False, "result": str(e), "at": time.time()}
    _save(s)
    return s["applied"]


@app.post("/api/undo")
async def undo():
    try:
        return await revit.call("revit_undo_last", {})
    except RevitError as e:
        raise HTTPException(409, str(e))


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")
