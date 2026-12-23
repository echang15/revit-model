"""Shared markup pipeline: Revit capture, image alignment, Gemini analysis, Revit steps.

Used by both web apps:
  markup_app/  - one batch review of all markups (ADR-0008)
  spec_app/    - each markup becomes its own spec, discussed and applied one to n at a time

Nothing here sends AI-written text into code: Revit steps are built from typed action fields,
and model groups go through the fixed GROUP_SCRIPT template (ADR-0010).
"""
import asyncio
import hashlib
import json
import pathlib
import time
import traceback

from . import vision
from .revit import RevitError, revit

PLAN_TYPES = {"FloorPlan", "CeilingPlan", "AreaPlan", "EngineeringPlan"}
TYPE_CATEGORIES = ["Walls", "Doors", "Windows", "Furniture", "Casework", "Plumbing Fixtures",
                   "Lighting Fixtures", "Generic Models", "Specialty Equipment"]
SKIP_CATEGORIES = {"Cameras", "Views", "Viewers", "Elevations", "Section Boxes", "Sun Path", "Scope Boxes",
                   "Grids", "Levels", "Reference Planes", "Matchline", "Lines", "<Room Separation>",
                   "Room Separation Lines", "Room Tags", "Door Tags", "Window Tags", "Dimensions"}
VIEW_TYPES = PLAN_TYPES | {"Elevation", "Section", "ThreeD", "Detail"}


# ----------------------------------------------------------------- helpers
def _val(row: dict, *names):
    vals = row.get("values") or {}
    for n in names:
        v = vals.get(n)
        if isinstance(v, dict) and v.get("hasValue"):
            return v.get("value")
        if n in row and row[n] not in (None, ""):
            return row[n]
    return None


def _num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() else f
    except (TypeError, ValueError):
        return v


async def list_views() -> list[dict]:
    d = await revit.call("revit_list_views", {"timeout_seconds": 60})
    vs = (d.get("data") or {}).get("views", [])
    return sorted([v for v in vs if v.get("type") in VIEW_TYPES],
                  key=lambda v: (v.get("type") not in PLAN_TYPES, v["name"]))


async def active_document() -> str | None:
    d = await revit.call("revit_documents", {"timeout_seconds": 15})
    return next((x.get("title") for x in d.get("data", []) if x.get("isActive")), None)


async def view_elements(view: str) -> list[dict]:
    out, offset = [], 0
    fields = ["category", "Family and Type", "Name", "Number", "Mark", "Type Mark", "Comments"]
    while True:
        d = await revit.call("revit_query_elements", {"view": view, "include_geometry": True, "fields": fields,
                                                       "limit": 500, "offset": offset, "timeout_seconds": 600})
        data = d.get("data") or {}
        for row in data.get("elements", []):
            cat = row.get("category") or _val(row, "category", "Category") or ""
            if cat in SKIP_CATEGORIES:
                continue
            bb = row.get("boundingBox") or {}
            bbox = None
            if bb.get("minMm") and bb.get("maxMm"):
                bbox = [bb["minMm"][0], bb["minMm"][1], bb["maxMm"][0], bb["maxMm"][1]]
            loc = row.get("roomCenterMm") or (
                [row["location"]["xMm"], row["location"]["yMm"]] if (row.get("location") or {}).get("type") == "point" else None)
            out.append({"id": row["id"], "category": cat, "family_type": _val(row, "Family and Type"),
                        "name": _val(row, "Name"), "number": _val(row, "Number"), "mark": _val(row, "Mark"),
                        "bbox": bbox, "point": loc})
        if not data.get("hasMore"):
            break
        offset += 500
    return out


async def types_text() -> str:
    try:
        d = await revit.call("revit_aggregate_elements", {"group_by": ["category", "type"],
                                                           "categories": TYPE_CATEGORIES, "timeout_seconds": 300})
    except RevitError:
        return ""
    groups = (d.get("data") or {}).get("groups") or (d.get("data") or {}).get("rows") or []
    by_cat: dict[str, list[str]] = {}
    for g in groups:
        key = g.get("key") or g.get("keys") or g.get("values") or g
        if isinstance(key, dict):
            cat, typ = key.get("category"), key.get("type")
        elif isinstance(key, list) and len(key) >= 2:
            cat, typ = key[0], key[1]
        else:
            continue
        if cat and typ:
            by_cat.setdefault(str(cat), []).append(str(typ))
    if not by_cat:  # unknown shape: hand Gemini the raw summary
        return json.dumps(d.get("data"))[:6000]
    return "\n".join(f"{c}: " + "; ".join(sorted(set(t))) for c, t in by_cat.items())


# ------------------------------------------------------------ the pipeline
async def analyze(folder: pathlib.Path, s: dict, progress, *, straighten_photos: bool = False):
    """Capture the view, align the markup, calibrate, and ask Gemini for the changes.

    Fills s["registration"], s["calibration"], s["analysis"] (and s["markup_file"] if the
    upload was a photo that had to be straightened), writes elements.json and types.txt.
    Sets s["status"] to "ready" or "error"; the caller saves.
    """
    try:
        progress(f"Exporting a clean image of '{s['view']}' from Revit…")
        original = folder / "original.png"
        original.unlink(missing_ok=True)
        await revit.call("revit_export_view", {"view": s["view"], "output_path": str(original), "pixel_size": 2400})

        progress("Reading the elements in the view…")
        elements = await view_elements(s["view"])
        (folder / "elements.json").write_text(json.dumps(elements))
        progress(f"{len(elements)} elements read. Reading available types…")
        types = await types_text()
        (folder / "types.txt").write_text(types, encoding="utf-8")

        markup = folder / s["markup_file"]
        reg = None
        if straighten_photos:
            progress("Checking whether the upload is an angled photo (perspective)…")
            reg = await asyncio.to_thread(vision.straighten, original, markup, folder / "markup_straightened.png")
            if reg:
                s["markup_file"] = "markup_straightened.png"
                markup = folder / s["markup_file"]
                progress(f"Photo straightened: {reg['inliers']} matching features; "
                         f"the AI reads the straightened copy.")
        if not reg:
            progress("Aligning the markup with the clean export (feature matching)…")
            reg = await asyncio.to_thread(vision.register, original, markup)
            if reg["method"] == "sift":
                progress(f"Aligned: {reg['inliers']} matching features, scale {reg['scale']}, "
                         f"rotation {reg['rotation_deg']}°.")
            else:
                progress("Could not align automatically; assuming the markup has the same framing as the view.")
        s["registration"] = reg

        rooms = [e for e in elements if e["category"] == "Rooms" and e.get("point") and e.get("name")]
        if s["view_type"] in PLAN_TYPES and len(rooms) >= 3:
            progress(f"Calibrating image ↔ model with {len(rooms)} room labels ({vision.MODEL})…")
            pts = await asyncio.to_thread(vision.locate_room_labels, original, rooms)
            byid = {r["id"]: r for r in rooms}
            pairs = [(byid[p.room_id]["point"][:2], (p.x, p.y)) for p in pts
                     if p.found and p.x is not None and p.room_id in byid]
            if len(pairs) >= 3:
                cal = vision.fit_calibration([m for m, _ in pairs], [i for _, i in pairs])
                s["calibration"] = cal
                progress(f"Calibrated from {cal['used']} of {cal['of']} labels (fit error {cal['rms']:.1f}/1000).")
            else:
                progress("Not enough room labels found; continuing without calibration.")
        geo = vision.Geo(reg, s.get("calibration"))

        progress(f"Comparing the markup with the model ({vision.MODEL}, this can take a minute)…")
        result = await asyncio.to_thread(
            vision.analyze, original, markup, view=s["view"], view_type=s["view_type"], level=s.get("level"),
            elements=elements, geo=geo, types_text=types, notes=s.get("notes", ""))
        a = result.model_dump()
        for c in a["changes"]:  # where each markup sits on the clean export, for the side-by-side view
            c["original_box"] = geo.box_to_original(c["markup_box"]) if len(c["markup_box"]) == 4 else None
        s["analysis"] = a
        s["status"] = "ready"
        progress(f"Found {len(result.changes)} change(s).")
    except Exception as e:  # noqa: BLE001
        s["status"], s["error"] = "error", f"{type(e).__name__}: {e}"
        progress("Failed: " + s["error"])
        (folder / "error.txt").write_text(traceback.format_exc())


def geo_for(s: dict) -> vision.Geo:
    return vision.Geo(s.get("registration") or {"matrix": [[1, 0, 0], [0, 1, 0]]}, s.get("calibration"))


def build_steps(elements: dict[int, dict], geo: vision.Geo, level: str | None,
                action: dict) -> tuple[list[dict], list[str]]:
    """Turn one reviewed action into revit_run_actions steps (+ issues that block it)."""
    k, ids, issues = action.get("kind"), [int(i) for i in action.get("element_ids") or []], []
    groups = [i for i in ids if elements.get(i, {}).get("category") == "Model Groups"]
    missing = [i for i in ids if i not in elements]
    if missing:
        issues.append(f"element id(s) not in this view: {missing}")
    if groups and k in ("move", "rotate", "delete"):
        # members of a listed group move/rotate/delete with it; listing them too would do it twice
        def inside(e, g, tol=50):
            a, b = e.get("bbox"), g.get("bbox")
            return a and b and a[0] >= b[0] - tol and a[1] >= b[1] - tol and a[2] <= b[2] + tol and a[3] <= b[3] + tol
        members = [i for i in ids if i not in groups and i in elements
                   and any(inside(elements[i], elements[g]) for g in groups)]
        if members:
            issues.append(f"ids {members} look like members of model group(s) {groups}, which already "
                          f"carry them; listing both would {k} them twice. Keep only the group.")

    def img_to_mm(p):
        if not geo.calibrated:
            issues.append("needs a calibrated plan view to place geometry")
            return None
        y, x = p
        return [round(v, 1) for v in geo.markup_to_model(x, y)]

    if k == "move":
        r_, u_ = (geo.axes() if geo.calibrated else ((1, 0), (0, 1)))
        mr, mu = float(action.get("move_right_mm") or 0), float(action.get("move_up_mm") or 0)
        dx, dy = round(r_[0] * mr + u_[0] * mu, 1), round(r_[1] * mr + u_[1] * mu, 1)
        if not ids: issues.append("no elements to move")
        others = [i for i in ids if i not in groups]
        steps = [{"action": "move", "args": {"element_ids": others, "dx_mm": dx, "dy_mm": dy}}] if others else []
        if groups:  # Revit's move action can't move model groups: fixed script template
            steps.append({"action": "group_move", "args": {"element_ids": groups, "dx_mm": dx, "dy_mm": dy}})
        return steps, issues
    if k == "rotate":
        ang = float(action.get("angle_deg") or 0)
        if geo.calibrated and geo.mirrored():
            ang = -ang
        others = [i for i in ids if i not in groups]
        steps = [{"action": "rotate", "args": {"element_ids": others, "angle_deg": ang}}] if others else []
        if groups:
            steps.append({"action": "group_rotate", "args": {"element_ids": groups, "angle_deg": ang}})
        return steps, issues
    if k == "delete":
        if not ids: issues.append("no elements to delete")
        return [{"action": "delete", "args": {"element_ids": ids}}], issues
    if k == "set_parameter":
        if not (action.get("parameter") and ids): issues.append("needs parameter and element ids")
        return [{"action": "set_parameter", "args": {"element_id": i, "parameter": action.get("parameter"),
                                                     "value": _num(action.get("value"))}} for i in ids], issues
    if k == "change_type":
        args = {"element_ids": ids, "type_name": action.get("type_name")}
        if action.get("family"): args["family"] = action["family"]
        if not action.get("type_name"): issues.append("needs type_name")
        return [{"action": "change_type", "args": args}], issues
    if k == "create_wall":
        a, b = action.get("start"), action.get("end")
        if not (a and b): issues.append("needs start and end points"); return [], issues
        sa, sb = img_to_mm(a), img_to_mm(b)
        if not (sa and sb): return [], issues
        sa, sb = vision.snap_segment(sa, sb)
        return [{"action": "create_wall", "args": {"start_mm": sa, "end_mm": sb, "level": level,
                                                   "wall_type": action.get("wall_type"),
                                                   "height_mm": float(action.get("height_mm") or 2743)}}], issues
    if k == "place_family":
        p = action.get("point")
        if not p: issues.append("needs a point"); return [], issues
        mm = img_to_mm(p)
        if not mm: return [], issues
        return [{"action": "place_family", "args": {"family": action.get("family"), "type_name": action.get("type_name"),
                                                    "x_mm": mm[0], "y_mm": mm[1], "level": level,
                                                    "rotation_deg": float(action.get("rotation_deg") or 0)}}], issues
    issues.append(action.get("manual_reason") or "manual change - not sent to Revit")
    return [], issues


def step_hash(steps) -> str:
    return hashlib.sha256(json.dumps(steps, sort_keys=True).encode()).hexdigest()[:16]


GROUP_SCRIPT = """// Purpose: Move/rotate model groups from an approved markup review ({mode})
public static class Script {{
  public static object Execute(ScriptContext ctx) {{
    var doc = ctx.Document;
    var log = new System.Text.StringBuilder();
    using (var t = new Autodesk.Revit.DB.Transaction(doc, "Markup review: move/rotate groups")) {{
      t.Start();
{ops}
      t.Commit();
    }}
    return log.ToString();
  }}
  static Autodesk.Revit.DB.Element Get(Autodesk.Revit.DB.Document doc, long id) {{
    var e = doc.GetElement(new Autodesk.Revit.DB.ElementId(id));
    if (e == null) throw new System.Exception("element " + id + " not found");
    return e;
  }}
}}"""


def group_script(steps: list[dict], dry_run: bool) -> str:
    """Fixed template: only element ids and numbers are filled in, never model-written code."""
    ops = []
    for st in steps:
        a = st["args"]
        for i in a["element_ids"]:
            i = int(i)
            if st["action"] == "group_move":
                dx, dy = float(a["dx_mm"]) / 304.8, float(a["dy_mm"]) / 304.8
                ops.append(f'      Autodesk.Revit.DB.ElementTransformUtils.MoveElement(doc, Get(doc, {i}L).Id, '
                           f'new Autodesk.Revit.DB.XYZ({dx!r}, {dy!r}, 0)); log.AppendLine("moved {i}");')
            else:
                ang = float(a["angle_deg"]) * 3.141592653589793 / 180
                ops.append(f'      {{ var e = Get(doc, {i}L); var bb = e.get_BoundingBox(null); '
                           f'var c = (bb.Min + bb.Max) / 2; '
                           f'Autodesk.Revit.DB.ElementTransformUtils.RotateElement(doc, e.Id, '
                           f'Autodesk.Revit.DB.Line.CreateBound(c, c + Autodesk.Revit.DB.XYZ.BasisZ), {ang!r}); '
                           f'log.AppendLine("rotated {i}"); }}')
    return GROUP_SCRIPT.format(mode="dry run" if dry_run else "commit", ops="\n".join(ops))


async def send(steps: list[dict], dry_run: bool) -> list:
    """Standard actions go through revit_run_actions (one undo step); groups use the fixed script."""
    std = [st for st in steps if not st["action"].startswith("group_")]
    grp = [st for st in steps if st["action"].startswith("group_")]
    results = []
    for i in range(0, len(std), 50):
        results.append(await revit.call("revit_run_actions", {"steps": std[i:i + 50], "dry_run": dry_run}))
    if grp:
        results.append(await revit.call("revit_execute_code", {"code": group_script(grp, dry_run),
                                                               "transaction": "group", "dry_run": dry_run}))
    return results


def stamp() -> str:
    return time.strftime("%H:%M:%S")
