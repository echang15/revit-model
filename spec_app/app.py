"""Markup Specs: one spec per markup change, discussed and applied one to n at a time.

Run:  .venv\\Scripts\\python -m uvicorn spec_app.app:app --host 127.0.0.1 --port 8766   (from the repo root)
  or  spec_app\\run.bat
Then open http://127.0.0.1:8766
"""
import asyncio
import contextlib
import json
import pathlib
import time
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from markup_app import pipeline, vision
from markup_app.revit import RevitError, revit

from . import specs as S

HERE = pathlib.Path(__file__).resolve().parent
RUNS = HERE / "runs"
RUNS.mkdir(exist_ok=True)
UPLOAD_TYPES = {".png", ".jpg", ".jpeg", ".webp"}


@contextlib.asynccontextmanager
async def lifespan(_app):
    await revit.start()
    yield
    await revit.stop()


app = FastAPI(title="Markup Specs", lifespan=lifespan)
SESSIONS: dict[str, dict] = {}
_revit_lock = asyncio.Lock()  # one preview/apply/undo at a time


# ----------------------------------------------------------------- storage
def _folder(s: dict) -> pathlib.Path:
    return RUNS / s["id"]


def _save(s: dict):
    _folder(s).joinpath("session.json").write_text(json.dumps(s, indent=1, default=str))
    if s.get("specs"):
        out = _folder(s) / "specs"
        out.mkdir(exist_ok=True)
        for spec in s["specs"]:
            steps, issues = _steps(s, spec)
            (out / f"{spec['id']}.md").write_text(S.markdown(s, spec, steps, issues, _elements(s)), encoding="utf-8")


def _load_all():
    for f in RUNS.glob("*/session.json"):
        with contextlib.suppress(Exception):
            s = json.loads(f.read_text())
            if s.get("status") == "analyzing":
                s["status"], s["error"] = "error", "interrupted (server restarted)"
            for spec in s.get("specs", []):
                spec.pop("thinking", None)
            SESSIONS[s["id"]] = s


_load_all()


def _progress(s: dict, msg: str):
    s.setdefault("log", []).append(f"{pipeline.stamp()}  {msg}")
    _save(s)


def _session(sid: str) -> dict:
    s = SESSIONS.get(sid)
    if not s:
        raise HTTPException(404, "No such review")
    return s


def _spec(s: dict, spec_id: str) -> dict:
    for spec in s.get("specs", []):
        if spec["id"] == spec_id:
            return spec
    raise HTTPException(404, f"No spec {spec_id}")


_ELEMENTS: dict[str, dict] = {}


def _elements(s: dict) -> dict[int, dict]:
    if s["id"] not in _ELEMENTS:
        rows = json.loads((_folder(s) / "elements.json").read_text())
        _ELEMENTS[s["id"]] = {e["id"]: e for e in rows}
    return _ELEMENTS[s["id"]]


def _steps(s: dict, spec: dict) -> tuple[list[dict], list[str]]:
    if not (_folder(s) / "elements.json").exists():
        return [], ["analysis not finished"]
    return pipeline.build_steps(_elements(s), pipeline.geo_for(s), s.get("level"), spec["action"])


def _check(s: dict, action: dict) -> dict:
    """Steps, blocking issues, and each step as an exact plain-language sentence."""
    if not (_folder(s) / "elements.json").exists():
        return {"steps": [], "issues": ["analysis not finished"], "lines": []}
    steps, issues = pipeline.build_steps(_elements(s), pipeline.geo_for(s), s.get("level"), action)
    return {"steps": steps, "issues": issues, "lines": S.describe(_elements(s), steps)}


def _check_text(s: dict, spec: dict) -> str:
    steps, issues = _steps(s, spec)
    if issues:
        return "blocked: " + "; ".join(issues)
    return f"ready to preview as {len(steps)} Revit step(s): {json.dumps(steps)}"


def _invalidate_preview(s: dict, spec_id: str | None = None):
    pv = s.get("preview")
    if pv and (spec_id is None or spec_id in pv.get("spec_ids", [])):
        s["preview"] = None


# ------------------------------------------------------------ the pipeline
async def _analyze(s: dict):
    await pipeline.analyze(_folder(s), s, lambda m: _progress(s, m), straighten_photos=True)
    if s["status"] == "ready":
        s["specs"] = [S.from_change(i + 1, c) for i, c in enumerate(s["analysis"]["changes"])]
        s["next_spec"] = len(s["specs"]) + 1
        _progress(s, f"Created {len(s['specs'])} spec(s), one per change.")
    _save(s)


# ------------------------------------------------------------------- API
_status = {"pending": False, "active": None}


@app.get("/api/status")
async def status():
    info = {"connected": revit.connected, "error": revit.error, "model": vision.MODEL,
            "chat_model": S.CHAT_MODEL, "active": _status["active"]}
    if not revit.connected:
        return info
    if _status["pending"] or _revit_lock.locked():
        info["busy"] = "Revit is busy with another job"
        return info
    _status["pending"] = True
    try:
        _status["active"] = info["active"] = await pipeline.active_document()
    except RevitError as e:
        if "No running Revit" in str(e):
            info["not_running"] = "Start Revit and open the model, with the Model MCP add-in loaded."
        else:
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
    ext = pathlib.Path(file.filename or "markup.png").suffix.lower() or ".png"
    if ext in (".heic", ".heif"):
        raise HTTPException(400, "HEIC isn't supported yet. On iPhone, set Camera > Formats > Most Compatible, "
                                 "or export the photo as JPEG.")
    if ext not in UPLOAD_TYPES:
        raise HTTPException(400, "Upload a PNG, JPG or WebP image")
    sid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    folder = RUNS / sid
    folder.mkdir()
    try:
        saved = await asyncio.to_thread(vision.normalize_upload, await file.read(), folder / "upload")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Could not read that image: {e}")
    s = {"id": sid, "view": view, "view_type": view_type, "level": level or None, "notes": notes,
         "upload_name": file.filename, "upload_file": saved.name, "markup_file": saved.name,
         "status": "analyzing", "created": time.time(), "log": [], "specs": [], "applies": []}
    SESSIONS[sid] = s
    _save(s)
    asyncio.create_task(_analyze(s))
    return {"id": sid}


@app.get("/api/sessions")
async def list_sessions():
    out = []
    for s in sorted(SESSIONS.values(), key=lambda s: s["created"], reverse=True):
        counts: dict[str, int] = {}
        for spec in s.get("specs", []):
            counts[spec["status"]] = counts.get(spec["status"], 0) + 1
        out.append({"id": s["id"], "view": s["view"], "status": s["status"], "created": s["created"], "counts": counts})
    return out


@app.get("/api/sessions/{sid}")
async def get_session(sid: str):
    s = _session(sid)
    out = dict(s)
    out["checks"] = {spec["id"]: _check(s, spec["action"]) for spec in s.get("specs", [])}
    return out


@app.get("/api/sessions/{sid}/files/{name}")
async def get_file(sid: str, name: str):
    p = (RUNS / sid / name).resolve()
    if p.parent != (RUNS / sid).resolve() or not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


@app.get("/api/sessions/{sid}/specs/{spec_id}.md")
async def spec_md(sid: str, spec_id: str):
    s = _session(sid)
    spec = _spec(s, spec_id)
    steps, issues = _steps(s, spec)
    return PlainTextResponse(S.markdown(s, spec, steps, issues, _elements(s)), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{sid}-{spec_id}.md"'})


@app.get("/api/sessions/{sid}/specs.md")
async def all_specs_md(sid: str):
    s = _session(sid)
    body = "\n\n---\n\n".join(S.markdown(s, spec, *_steps(s, spec), _elements(s)) for spec in s.get("specs", []))
    return PlainTextResponse(body, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{sid}-specs.md"'})


# ------------------------------------------------------------ spec edits
class SpecEdit(BaseModel):
    title: str | None = None
    description: str | None = None
    markup_text: str | None = None
    action: dict | None = None
    status: str | None = None
    note: str | None = None
    proposed_change: str | None = None  # exact proposal text (manual specs)
    executor: str | None = None         # "claude": Claude Code carries it out through the Revit MCP (ADR-0013)
    by: str | None = None               # who made the edit, for the history; default "reviewer"


class NewSpec(BaseModel):
    title: str
    description: str
    markup_text: str | None = None
    reading_notes: str | None = None
    proposed_change: str
    markup_box: list[float] | None = None  # [y0, x0, y1, x1], 0-1000 on the upload
    by: str = "Claude Code"


@app.post("/api/sessions/{sid}/specs")
async def add_spec(sid: str, body: NewSpec):
    """Add a spec for a markup the analysis missed. It is a manual spec carried out by Claude Code (ADR-0013)."""
    s = _session(sid)
    n = s["next_spec"]
    s["next_spec"] += 1
    spec = S.from_change(n, {"title": body.title, "description": body.description, "markup_text": body.markup_text,
                             "reading_notes": body.reading_notes, "confidence": 1, "proposed_change": body.proposed_change,
                             "markup_box": body.markup_box, "original_box": body.markup_box,
                             "action": {"kind": "manual", "element_ids": [], "manual_reason": "Carried out by Claude Code through the Revit MCP"}})
    spec["executor"] = "claude"
    spec["origin"] = f"added by {body.by} (missed by the analysis)"
    S.record(spec, body.by, "created: markup missed by the analysis")
    s["specs"].append(spec)
    _save(s)
    return spec


@app.patch("/api/sessions/{sid}/specs/{spec_id}")
async def edit_spec(sid: str, spec_id: str, edit: SpecEdit):
    s = _session(sid)
    spec = _spec(s, spec_id)
    before = S.snapshot(spec)
    updates = {k: getattr(edit, k) for k in ("title", "description", "markup_text", "proposed_change", "executor")
               if getattr(edit, k) is not None and getattr(edit, k) != spec.get(k)}
    if edit.action is not None:
        try:
            act = vision.Action(**edit.action).model_dump()  # validate the shape
        except Exception as e:  # noqa: BLE001
            raise HTTPException(400, f"Invalid action: {e}")
        if act != spec["action"]:
            updates["action"] = act
    if updates:
        if spec["status"] == "applied":
            raise HTTPException(409, "This spec is already applied in Revit. Undo it first, or start a new spec.")
        spec.update(updates)
        S.record(spec, edit.by or "reviewer", "edited " + ", ".join(updates), before)
        _invalidate_preview(s, spec_id)
        if spec["status"] == "approved":
            spec["status"] = "open"
            S.record(spec, "app", "back to open: approved spec was edited")
    if edit.status and edit.status != spec["status"]:
        if edit.status not in ("open", "approved", "rejected", "done"):
            raise HTTPException(400, "Status can be open, approved, rejected or done")
        if spec["status"] == "applied":
            raise HTTPException(409, "Applied specs change status only through undo")
        S.record(spec, edit.by or "reviewer", f"status {spec['status']} → {edit.status}" + (f" ({edit.note})" if edit.note else ""))
        spec["status"] = edit.status
        _invalidate_preview(s, spec_id)  # a preview is only good for the specs and statuses it was made with
    _save(s)
    return await get_session(sid)


class ChatMsg(BaseModel):
    message: str


@app.post("/api/sessions/{sid}/specs/{spec_id}/chat")
async def chat(sid: str, spec_id: str, msg: ChatMsg):
    s = _session(sid)
    spec = _spec(s, spec_id)
    text = msg.message.strip()
    if not text:
        raise HTTPException(400, "Empty message")
    if spec.get("thinking"):
        raise HTTPException(409, "Still answering the previous message")
    spec["thinking"] = True
    try:
        r = await asyncio.to_thread(S.chat, _folder(s), s, spec, text, _check_text(s, spec))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Gemini didn't answer: {type(e).__name__}: {e}")
    finally:
        spec.pop("thinking", None)
    now = time.time()
    spec["chat"].append({"role": "user", "text": text, "at": now})
    turn = {"role": "ai", "text": r.reply, "at": time.time(), "model": S.CHAT_MODEL}
    if r.split and len(r.split) >= 2:
        turn["proposal"] = {"type": "split", "drafts": [d.model_dump() for d in r.split], "state": "open"}
    elif r.revision:
        turn["proposal"] = {"type": "revision", "drafts": [r.revision.model_dump()], "state": "open"}
    for d in (turn.get("proposal") or {}).get("drafts", []):
        d["check"] = _check(s, d["action"])
    if turn.get("proposal"):  # only the newest proposal can be accepted
        for m in spec["chat"]:
            if m.get("proposal", {}).get("state") == "open":
                m["proposal"]["state"] = "superseded"
    spec["chat"].append(turn)
    _save(s)
    return await get_session(sid)


class ProposalAction(BaseModel):
    turn: int  # index into spec.chat
    accept: bool


@app.post("/api/sessions/{sid}/specs/{spec_id}/proposal")
async def proposal(sid: str, spec_id: str, req: ProposalAction):
    s = _session(sid)
    spec = _spec(s, spec_id)
    if not (0 <= req.turn < len(spec["chat"])) or not spec["chat"][req.turn].get("proposal"):
        raise HTTPException(404, "No proposal there")
    p = spec["chat"][req.turn]["proposal"]
    if p["state"] != "open":
        raise HTTPException(409, f"That proposal is {p['state']}")
    if not req.accept:
        p["state"] = "dismissed"
        _save(s)
        return await get_session(sid)
    if spec["status"] == "applied":
        raise HTTPException(409, "This spec is already applied in Revit. Undo it first.")
    before = S.snapshot(spec)
    if p["type"] == "revision":
        d = p["drafts"][0]
        for k in S.SPEC_FIELDS:
            spec[k] = d.get(k)
        S.record(spec, "reviewer", f"accepted Gemini's revision (turn {req.turn + 1})", before)
        if spec["status"] == "approved":
            spec["status"] = "open"
    else:  # split: this spec is replaced by new ones that keep its place on the image
        new_ids = []
        idx = s["specs"].index(spec)
        for j, d in enumerate(p["drafts"]):
            n = s["next_spec"]
            s["next_spec"] += 1
            ns = S.from_change(n, {**d, "markup_box": spec.get("markup_box"), "original_box": spec.get("original_box")})
            ns["origin"] = f"split from {spec['id']}"
            S.record(ns, "reviewer", f"created by accepting Gemini's split of {spec['id']}")
            s["specs"].insert(idx + 1 + j, ns)
            new_ids.append(ns["id"])
        spec["status"] = "rejected"
        spec["replaced_by"] = new_ids
        S.record(spec, "reviewer", f"split into {', '.join(new_ids)} (accepted Gemini's proposal)", before)
    p["state"] = "accepted"
    _invalidate_preview(s, spec_id)
    _save(s)
    return await get_session(sid)


# ------------------------------------------------------- Revit: one to n specs
class PreviewReq(BaseModel):
    spec_ids: list[str]


def _plan(s: dict, spec_ids: list[str]):
    plan, steps, ready = [], [], []
    for spec_id in spec_ids:
        spec = _spec(s, spec_id)
        st, issues = _steps(s, spec)
        if spec["status"] != "approved":  # only approved specs go to Revit
            issues = [f"spec is {spec['status']}, not approved"]
        plan.append({"spec_id": spec_id, "steps": st, "issues": issues})
        if st and not issues:
            steps.extend(st)
            ready.append(spec_id)
    return plan, steps, ready


@app.post("/api/sessions/{sid}/preview")
async def preview(sid: str, req: PreviewReq):
    s = _session(sid)
    if s["status"] != "ready":
        raise HTTPException(400, "Analysis not ready")
    if not req.spec_ids:
        raise HTTPException(400, "Choose at least one spec")
    plan, steps, ready = _plan(s, req.spec_ids)
    if not ready:  # nothing sendable: say why, and keep any earlier preview as it was
        raise HTTPException(400, "Nothing to send: " + "; ".join(f"{p['spec_id']} {', '.join(p['issues']) or 'has no steps'}"
                                                              for p in plan))
    result, ok = None, False
    if steps:
        async with _revit_lock:
            try:
                result, ok = await pipeline.send(steps, dry_run=True), True
            except RevitError as e:
                result = str(e)
    s["preview"] = {"requested": req.spec_ids, "spec_ids": ready, "plan": plan, "steps": steps, "ok": ok,
                    "result": result, "hash": pipeline.step_hash(steps) if ok else None, "at": time.time()}
    for spec_id in ready:
        S.record(_spec(s, spec_id), "app", f"Revit dry run {'passed' if ok else 'failed'}"
                 + (f" (with {', '.join(x for x in ready if x != spec_id)})" if len(ready) > 1 else ""))
    _save(s)
    return await get_session(sid)


class ApplyReq(BaseModel):
    hash: str


@app.post("/api/sessions/{sid}/apply")
async def apply(sid: str, req: ApplyReq):
    s = _session(sid)
    pv = s.get("preview") or {}
    if not pv.get("ok") or pv.get("hash") != req.hash:
        raise HTTPException(409, "Preview these exact specs successfully before applying")
    _, steps, ready = _plan(s, pv["spec_ids"])  # the specs must not have changed since the preview
    if ready != pv["spec_ids"] or pipeline.step_hash(steps) != pv["hash"]:
        s["preview"] = None
        _save(s)
        raise HTTPException(409, "These specs changed after the preview. Preview again.")
    async with _revit_lock:
        try:
            results = await pipeline.send(steps, dry_run=False)
            entry = {"spec_ids": ready, "steps": steps, "ok": True, "result": results,
                     "undo_entries": len(results), "at": time.time()}
        except RevitError as e:
            entry = {"spec_ids": ready, "steps": steps, "ok": False, "result": str(e), "at": time.time()}
    s.setdefault("applies", []).append(entry)
    s["preview"] = None  # any other preview was made against the model before this change
    for spec_id in ready:
        spec = _spec(s, spec_id)
        if entry["ok"]:
            spec["status"] = "applied"
            spec["applied"] = {"at": entry["at"], "with": [x for x in ready if x != spec_id],
                               "apply_index": len(s["applies"]) - 1}
            S.record(spec, "reviewer", "applied in Revit" + (f" with {', '.join(spec['applied']['with'])}"
                                                            if spec["applied"]["with"] else ""))
        else:
            S.record(spec, "app", f"apply failed: {str(entry['result'])[:200]}")
    _save(s)
    return await get_session(sid)


@app.post("/api/sessions/{sid}/undo")
async def undo(sid: str):
    """Undo this review's latest apply (only while it is still the latest edit in Revit)."""
    s = _session(sid)
    last = next((a for a in reversed(s.get("applies", [])) if a.get("ok") and not a.get("undone")), None)
    if not last:
        raise HTTPException(400, "Nothing from this review to undo")
    async with _revit_lock:
        done = 0
        try:
            for _ in range(last.get("undo_entries", 1)):
                await revit.call("revit_undo_last", {})
                done += 1
        except RevitError as e:
            if done == 0:
                raise HTTPException(409, f"Revit refused the undo: {e}")
            last["undo_partial"] = f"{done} of {last['undo_entries']} undo steps; then: {e}"
    last["undone"] = time.time()
    for spec_id in last["spec_ids"]:
        spec = _spec(s, spec_id)
        spec["status"] = "approved"
        if spec.get("applied"):
            spec["applied"]["undone"] = True
        S.record(spec, "reviewer", "undone in Revit" + (" (partially, see review log)" if last.get("undo_partial") else ""))
    _save(s)
    return await get_session(sid)


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")
