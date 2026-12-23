"""Specs: one per markup, each with its own conversation with Gemini.

A spec starts as one change from the markup analysis. The person can talk it through with
Gemini (which sees a close-up of the ink, the same area of the model and the nearby elements),
accept or dismiss the revisions Gemini proposes, edit it by hand, and then preview and apply it
on its own or together with other specs.

Gemini only ever *proposes*: a revision changes a spec only when the person accepts it, and every
change is kept in the spec's history (ADR-0008, ADR-0012).
"""
import io
import json
import os
import pathlib
import time
from typing import Optional

from google.genai import types
from PIL import Image
from pydantic import BaseModel, Field

from markup_app import vision

CHAT_MODEL = os.environ.get("GEMINI_CHAT_MODEL", vision.MODEL)
STATUSES = ("open", "approved", "rejected", "applied", "done")
SPEC_FIELDS = ("title", "description", "markup_text", "reading_notes", "confidence", "proposed_change", "action")


# ------------------------------------------------------------------ creation
def from_change(n: int, c: dict) -> dict:
    return {"id": f"S{n}", "n": n, "title": c["title"], "description": c["description"],
            "markup_text": c.get("markup_text"), "reading_notes": c.get("reading_notes"),
            "confidence": c.get("confidence", 0), "proposed_change": c.get("proposed_change"),
            "markup_box": c.get("markup_box"),
            "original_box": c.get("original_box"), "action": c["action"], "status": "open",
            "origin": "markup analysis", "chat": [], "history": [], "created": time.time()}


def snapshot(spec: dict) -> dict:
    return {k: spec.get(k) for k in SPEC_FIELDS}


def record(spec: dict, by: str, note: str, before: dict | None = None):
    spec["history"].append({"at": time.time(), "by": by, "note": note, "before": before})


# ------------------------------------------------------------------- crops
def crop(path: pathlib.Path, box: list[float] | None, pad: float = 0.35, min_side: int = 900) -> bytes | None:
    """PNG close-up of a [ymin,xmin,ymax,xmax] 0-1000 box, padded and upscaled for reading ink."""
    if not box or len(box) != 4:
        return None
    im = Image.open(path).convert("RGB")
    W, H = im.size
    y0, x0, y1, x1 = (v / 1000 for v in box)
    p = pad * max(x1 - x0, (y1 - y0) * H / W, 0.05)
    x0, x1 = max(0, x0 - p), min(1, x1 + p)
    y0, y1 = max(0, y0 - p * W / H), min(1, y1 + p * W / H)
    c = im.crop((int(x0 * W), int(y0 * H), max(int(x1 * W), int(x0 * W) + 2), max(int(y1 * H), int(y0 * H) + 2)))
    k = max(1.0, min_side / max(c.size))
    if k > 1:
        c = c.resize((int(c.width * k), int(c.height * k)), Image.LANCZOS)
    buf = io.BytesIO()
    c.save(buf, "PNG")
    return buf.getvalue()


# -------------------------------------------------------------------- chat
class SpecDraft(BaseModel):
    title: str
    description: str = Field(description="what the change is and how it will be done in Revit")
    markup_text: Optional[str] = Field(None, description="exact transcription of the ink")
    reading_notes: Optional[str] = Field(None, description="anything hard to read or ambiguous")
    confidence: float = Field(description="0-1")
    proposed_change: str = Field(description="exactly what will change, as plain instructions naming each "
                                             "element (name + id) and its before -> after; for manual items, "
                                             "the exact change the reviewer should make by hand. Never a question.")
    action: vision.Action


class ChatReply(BaseModel):
    reply: str = Field(description="your answer to the person: plain text, short paragraphs, no markdown headings")
    revision: Optional[SpecDraft] = Field(
        None, description="ONLY when the person asked to change this spec, or agreed to a fix you suggested: "
                          "the FULL revised spec. The person must accept it before anything changes.")
    split: Optional[list[SpecDraft]] = Field(
        None, description="ONLY when the person asked to split this markup into several separate specs: "
                          "the full list of specs that replace this one (2 or more).")


CHAT_PROMPT = """You are an architectural project assistant. An architect's redline markups have been
split into separate SPECS, one per proposed change. You are talking through ONE spec with the
person reviewing it. They may ask questions, challenge your reading, or ask you to change it.

VIEW: "{view}" ({view_type}{level}). The markup is {source}.
Images in the first message: the FULL marked-up image, a CLOSE-UP of this spec's markup, and the
SAME AREA in the current Revit model (clean export). All coordinates are normalized 0-1000 [y, x]
on the full marked-up image.

THIS SPEC ({spec_id}), as it stands now:
{spec_json}

Revit check of this spec right now: {check}

OTHER SPECS from the same markup (for reference; do not change them here):
{others}

How a spec becomes a Revit edit (one action per spec):
- move: element_ids + move_right_mm / move_up_mm (directions as seen on the marked-up image{dir_hint}).
- rotate: element_ids + angle_deg (counter-clockwise as seen on the image).
- delete: element_ids.
- set_parameter: element_ids + parameter (exact Revit name, e.g. "Name", "Number", "Mark", "Comments",
  "Width") + value (lengths in mm as a number string).
- change_type: element_ids + type_name (prefer AVAILABLE TYPES) + family if known.
- create_wall: start/end [y,x] on the marked-up image + wall_type + height_mm.
- place_family: point [y,x] on the marked-up image + family + type_name (unhosted families only).
- manual: what the actions above can't do (new hosted doors/windows, loading families, ceilings,
  roofs) + manual_reason, and proposed_change says exactly what the reviewer should do by hand.
  Swapping an EXISTING door/window for another type is change_type, not manual.
- A model group carries its members: list the group id OR its members, never both.
If one markup needs two different actions, propose splitting it into separate specs.
{scale_hint}
Rules:
- The person is a REVIEWER: they approve or reject. Do not ask them to fill in details or choose
  between options. Decide, recommend ONE concrete change, and return it as a revision; they will
  accept, dismiss, or tell you what to change. Do not end your reply with a question.
- If this spec is manual or vague, your first job is to turn it into an exact proposal: an
  executable action if one fits, otherwise an exact by-hand instruction in proposed_change.
- Be direct and brief. Lead with the answer. Say plainly when you are unsure.
- Re-read the ink in the close-up when asked about text or dimensions. Transcribe character by
  character; take distances only from the ink (1 in = 25.4 mm). Say if a digit is obscured.
- Only use element ids from the ELEMENT TABLE. Never invent ids, types or parameters.
- Return `revision` or `split` when the person asks for a change, or when your answer shows the
  spec should change (a misread, a wrong element, a vague or manual spec you can make exact).
  For a pure question whose answer leaves the spec as it is, leave them empty. When you do return one, the reply
  says in one or two sentences what you PROPOSE to change ("I propose…"), never that you have
  changed it: nothing changes until the person accepts the proposal.
- Do not claim anything has been changed in Revit: only the person can preview and apply.

ELEMENT TABLE near this markup (id | category | family: type | name | model bbox mm{img_col}):
{table}

AVAILABLE TYPES (in use in this model):
{types}
"""


def _context(folder: pathlib.Path, s: dict, spec: dict, check: str) -> str:
    elements = json.loads((folder / "elements.json").read_text())
    geo = vision.Geo(s["registration"], s.get("calibration"))
    region = None
    if spec.get("markup_box") and len(spec["markup_box"]) == 4:
        y0, x0, y1, x1 = spec["markup_box"]
        g = 150
        region = [y0 - g, x0 - g, y1 + g, x1 + g]
    ids = set(int(i) for i in (spec["action"].get("element_ids") or []))
    rows = vision.element_rows(elements, geo, region, ids)[:600]
    dir_hint, scale_hint, img_col = vision.geometry_hints(geo, "the marked-up image")
    types_file = folder / "types.txt"
    others = "\n".join(f"- {o['id']} [{o['status']}] {o['title']}: {o['action'].get('kind')}"
                       for o in s["specs"] if o["id"] != spec["id"]) or "-"
    source = ("a phone photo of the printed view, straightened to the view's axes"
              if (s.get("registration") or {}).get("straightened") else "a screenshot or scan of the view")
    return CHAT_PROMPT.format(
        view=s["view"], view_type=s["view_type"], level=f", level {s['level']}" if s.get("level") else "",
        source=source, spec_id=spec["id"], spec_json=json.dumps(snapshot(spec), indent=1), check=check,
        others=others, dir_hint=dir_hint, scale_hint=scale_hint, img_col=img_col, table="\n".join(rows),
        types=(types_file.read_text(encoding="utf-8") if types_file.exists() else "") or "-")


def _model_turn_text(m: dict) -> str:
    t = m["text"]
    p = m.get("proposal")
    if p:
        what = "a revision" if p["type"] == "revision" else f"a split into {len(p['drafts'])} specs"
        t += f"\n[I proposed {what}. The person {p['state']} it.]"
    return t


def chat(folder: pathlib.Path, s: dict, spec: dict, message: str, check: str) -> ChatReply:
    """One conversation turn about one spec. Stateless: the whole thread is sent each time."""
    first = [types.Part.from_text(text="FULL MARKED-UP IMAGE:"), vision._img(folder / s["markup_file"])]
    close = crop(folder / s["markup_file"], spec.get("markup_box"))
    if close:
        first += [types.Part.from_text(text="CLOSE-UP OF THIS SPEC'S MARKUP:"),
                  types.Part.from_bytes(data=close, mime_type="image/png")]
    model_area = crop(folder / "original.png", spec.get("original_box"))
    if model_area:
        first += [types.Part.from_text(text="SAME AREA IN THE CURRENT REVIT MODEL:"),
                  types.Part.from_bytes(data=model_area, mime_type="image/png")]
    turns = spec["chat"] + [{"role": "user", "text": message}]
    contents = []
    for i, m in enumerate(turns):
        if m["role"] == "user":
            parts = (first if i == 0 else []) + [types.Part.from_text(text=m["text"])]
            contents.append(types.Content(role="user", parts=parts))
        else:
            contents.append(types.Content(role="model", parts=[types.Part.from_text(text=_model_turn_text(m))]))
    cfg = types.GenerateContentConfig(
        system_instruction=_context(folder, s, spec, check), response_mime_type="application/json",
        response_schema=ChatReply, media_resolution=types.MediaResolution.MEDIA_RESOLUTION_HIGH)
    r = vision._client().models.generate_content(model=CHAT_MODEL, contents=contents, config=cfg)
    if r.parsed is None:
        raise RuntimeError(f"Gemini returned no structured reply: {(r.text or '')[:400]}")
    return r.parsed


# ---------------------------------------------------------------- markdown
KIND_LABEL = {"move": "Move", "rotate": "Rotate", "delete": "Delete", "set_parameter": "Set parameter",
              "change_type": "Change type", "create_wall": "New wall", "place_family": "Place family",
              "manual": "Manual (not sent to Revit)"}


def _t(ts) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "-"


def markdown(s: dict, spec: dict, steps: list[dict], issues: list[str], elements: dict | None = None) -> str:
    a = spec["action"]
    fields = {k: v for k, v in a.items() if v not in (None, [], "") and k != "kind"}
    lines = [f"# {spec['id']}: {spec['title']}", "",
             f"- **Status:** {spec['status']}",
             f"- **Source:** markup review `{s['id']}`, view *{s['view']}*, uploaded {_t(s['created'])}",
             f"- **Origin:** {spec.get('origin', 'markup analysis')}",
             f"- **AI confidence:** {round((spec.get('confidence') or 0) * 100)}%", ""]
    if spec.get("markup_text"):
        lines += ["## Markup", "", f"> {spec['markup_text']}", ""]
    lines += ["## Change", "", spec["description"], ""]
    if spec.get("proposed_change"):
        lines += ["**Proposed:** " + spec["proposed_change"], ""]
    if spec.get("reading_notes"):
        lines += [f"**Reading note:** {spec['reading_notes']}", ""]
    lines += ["## Revit action", "", f"**{KIND_LABEL.get(a.get('kind'), a.get('kind'))}**", ""]
    if steps:
        lines += [f"- {x}" for x in describe(elements or {}, steps)] + [""]
    if fields:
        lines += ["| Field | Value |", "|---|---|"] + [f"| {k} | {json.dumps(v) if not isinstance(v, str) else v} |"
                                                       for k, v in fields.items()] + [""]
    if steps:
        lines += ["Revit steps (as they would be sent):", "", "```json", json.dumps(steps, indent=1), "```", ""]
    if issues:
        lines += ["Open issues: " + "; ".join(issues), ""]
    if spec.get("applied"):
        ap = spec["applied"]
        lines += [f"**Applied to Revit** {_t(ap['at'])}, together with {', '.join(ap['with']) or 'no other specs'}"
                  + (" (later undone)" if ap.get("undone") else "") + ".", ""]
    if spec["chat"]:
        lines += ["## Conversation", ""]
        for m in spec["chat"]:
            who = "Reviewer" if m["role"] == "user" else f"Gemini ({m.get('model', CHAT_MODEL)})"
            lines += [f"**{who}** · {_t(m.get('at'))}", "", m["text"], ""]
            if m.get("proposal"):
                p = m["proposal"]
                lines += [f"*Proposed {p['type']}: {p['state']}.*", ""]
    if spec["history"]:
        lines += ["## History", ""] + [f"- {_t(h['at'])} · {h['by']}: {h['note']}" for h in spec["history"]] + [""]
    return "\n".join(lines)


# ------------------------------------------------- plain-language Revit edits
def ftin(mm: float) -> str:
    """mm -> feet-inches, to the nearest 1/4 inch."""
    q = round(abs(mm) / 25.4 * 4) / 4
    ft, inch = int(q // 12), q - 12 * int(q // 12)
    i = f"{inch:g}".replace(".25", " 1/4").replace(".5", " 1/2").replace(".75", " 3/4")
    return f"{ft}'-{i}\""


def _room_name(e: dict) -> str | None:
    """Revit reports a room's element name as "<Name> <Number>"; the Name parameter is without it."""
    name, num = e.get("name"), e.get("number")
    if name and num and str(name).endswith(" " + str(num)):
        return str(name)[: -len(str(num)) - 1]
    return name


def _el(elements: dict, i) -> str:
    e = elements.get(int(i))
    if not e:
        return f"element {i} (not in this view)"
    if e.get("category") == "Rooms":
        num = f", number {e['number']}" if e.get("number") else ""
        return f"room “{_room_name(e)}” (id {i}{num})"
    label = e.get("name") or e.get("family_type") or e.get("category")
    ft = e.get("family_type")
    kind = ft if ft and e.get("name") and ft != e["name"] and e.get("category") != "Model Groups" else None
    return f"“{label}” ({e.get('category')}{', ' + kind if kind else ''}, id {i})"


def _els(elements: dict, ids) -> str:
    return ", ".join(_el(elements, i) for i in ids) or "no elements"


def _dir(dx: float, dy: float) -> str:
    parts = []
    if abs(dx) >= 0.5:
        parts.append(f"{ftin(dx)} {'east' if dx > 0 else 'west'}")
    if abs(dy) >= 0.5:
        parts.append(f"{ftin(dy)} {'north' if dy > 0 else 'south'}")
    return " and ".join(parts) or "0\""


CURRENT = {"name": "name", "number": "number", "mark": "mark"}


def describe(elements: dict, steps: list[dict]) -> list[str]:
    """Each Revit step as one exact sentence. Built from the steps that will be sent, not from
    the AI's wording, so what the reviewer reads is what Revit gets."""
    out = []
    for st in steps:
        a, k = st["args"], st["action"]
        if k in ("move", "group_move"):
            out.append(f"Move {_els(elements, a['element_ids'])} {_dir(a['dx_mm'], a['dy_mm'])} "
                       f"({a['dx_mm']:+.0f}, {a['dy_mm']:+.0f} mm in model X, Y).")
        elif k in ("rotate", "group_rotate"):
            ang = float(a["angle_deg"])
            out.append(f"Rotate {_els(elements, a['element_ids'])} {abs(ang):g}° "
                       f"{'counter-clockwise' if ang > 0 else 'clockwise'} (model plan) about its centre.")
        elif k == "delete":
            out.append(f"Delete {_els(elements, a['element_ids'])}.")
        elif k == "set_parameter":
            e = elements.get(int(a["element_id"]), {})
            cur = e.get(CURRENT.get(str(a["parameter"]).lower(), ""), None)
            if str(a["parameter"]).lower() == "name" and e.get("category") == "Rooms":
                cur = _room_name(e)
            was = f"“{cur}” → " if cur not in (None, "") else ""
            out.append(f"On {_el(elements, a['element_id'])}, set {a['parameter']}: {was}“{a['value']}”.")
        elif k == "change_type":
            ids = a["element_ids"]
            olds = sorted({str(elements.get(int(i), {}).get("family_type") or "?") for i in ids})
            new = f"{a['family']}: {a['type_name']}" if a.get("family") else a["type_name"]
            out.append(f"Change the type of {_els(elements, ids)} from “{' / '.join(olds)}” to “{new}”.")
        elif k == "create_wall":
            (x0, y0), (x1, y1) = a["start_mm"], a["end_mm"]
            length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
            out.append(f"Add a new wall “{a.get('wall_type') or 'default type'}”, {ftin(length)} long and "
                       f"{ftin(a['height_mm'])} high on level {a.get('level')}, from ({x0:.0f}, {y0:.0f}) "
                       f"to ({x1:.0f}, {y1:.0f}) mm.")
        elif k == "place_family":
            fam = f"{a.get('family')}: {a.get('type_name')}" if a.get("family") else a.get("type_name")
            out.append(f"Place “{fam}” at ({a['x_mm']:.0f}, {a['y_mm']:.0f}) mm on level {a.get('level')}"
                       + (f", rotated {a['rotation_deg']:g}°" if a.get("rotation_deg") else "") + ".")
        else:
            out.append(f"{k}: {json.dumps(a)}")
    return out
