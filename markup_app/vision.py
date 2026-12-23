"""Gemini vision + geometry: read architect markups and tie them to model coordinates.

Three coordinate frames, all images normalized 0..1000 with y pointing down:
  markup   - the architect's screenshot (what Gemini reasons about)
  original - the clean Revit export of the same view
  model    - Revit internal coordinates in mm
markup -> original comes from SIFT feature matching (OpenCV), original -> model from
room-label calibration (Gemini locates room tags whose model positions are known).
"""
import os
import pathlib
from typing import Literal, Optional

import cv2
import numpy as np
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-pro-preview")
_CLIENT: genai.Client | None = None


def _client() -> genai.Client:
    """One shared client: google-genai closes a client when the object is garbage-collected."""
    global _CLIENT
    if _CLIENT is None:
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            for line in (ROOT / ".env").read_text().splitlines():
                if line.startswith("GEMINI_API_KEY="):
                    key = line.split("=", 1)[1].strip()
        if not key:
            raise RuntimeError("GEMINI_API_KEY missing (.env)")
        _CLIENT = genai.Client(api_key=key)
    return _CLIENT


def _img(path: pathlib.Path) -> types.Part:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return types.Part.from_bytes(data=path.read_bytes(), mime_type=mime)


def _config(schema):
    return types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema,
                                       media_resolution=types.MediaResolution.MEDIA_RESOLUTION_HIGH)


def _affine_inv(A):
    """Inverse of a 2x3 affine."""
    L, t = A[:, :2], A[:, 2]
    Li = np.linalg.inv(L)
    return np.c_[Li, -Li @ t]


def _apply(A, x, y):
    v = A @ np.array([x, y, 1.0])
    return float(v[0]), float(v[1])


# ------------------------------------------------- markup -> original (OpenCV)
def register(original: pathlib.Path, markup: pathlib.Path) -> dict:
    """Similarity transform from markup-normalized to original-normalized coords."""
    a = cv2.imread(str(original), cv2.IMREAD_GRAYSCALE)
    b = cv2.imread(str(markup), cv2.IMREAD_GRAYSCALE)
    (ha, wa), (hb, wb) = a.shape, b.shape
    sift = cv2.SIFT_create(nfeatures=12000)
    ka, da = sift.detectAndCompute(a, None)
    kb, db = sift.detectAndCompute(b, None)
    out = {"method": "identity", "inliers": 0, "matrix": [[1, 0, 0], [0, 1, 0]]}
    if da is None or db is None or len(ka) < 20 or len(kb) < 20:
        return out
    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(db, da, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < 15:
        return out
    src = np.float32([kb[m.queryIdx].pt for m in good])
    dst = np.float32([ka[m.trainIdx].pt for m in good])
    M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=3.0,
                                         maxIters=5000, confidence=0.999)
    if M is None or int(inl.sum()) < 15:
        return out
    # pixel transform -> normalized transform
    Sb = np.diag([wb / 1000, hb / 1000, 1.0])
    Sa_inv = np.diag([1000 / wa, 1000 / ha])
    A = Sa_inv @ (np.vstack([M, [0, 0, 1]]) @ Sb)[:2]
    scale = float(np.sqrt(abs(np.linalg.det(M[:, :2]))))
    rot = float(np.degrees(np.arctan2(M[1, 0], M[0, 0])))
    return {"method": "sift", "inliers": int(inl.sum()), "matches": len(good), "matrix": A.tolist(),
            "scale": round(scale, 3), "rotation_deg": round(rot, 2)}


# ----------------------------------------------- phone photos (perspective)
MAX_UPLOAD_PX = 4000


def normalize_upload(data: bytes, out_stem: pathlib.Path) -> pathlib.Path:
    """Apply EXIF rotation (phone photos), cap the size, and save as PNG or JPEG.

    Gemini and OpenCV then see the same upright pixels the person saw.
    """
    import io
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(data))
    fmt = (im.format or "").upper()
    im = ImageOps.exif_transpose(im)
    if max(im.size) > MAX_UPLOAD_PX:
        im.thumbnail((MAX_UPLOAD_PX, MAX_UPLOAD_PX), Image.LANCZOS)
    if fmt == "PNG":
        out = out_stem.with_suffix(".png")
        im.save(out)
    else:  # photos: JPEG keeps them small
        out = out_stem.with_suffix(".jpg")
        im.convert("RGB").save(out, quality=92)
    return out


def _match(a_gray, b_gray, max_side=3000):
    """SIFT + ratio test. Returns (pts_b, pts_a) in full-resolution pixels, or None."""
    def shrink(g):
        k = min(1.0, max_side / max(g.shape))
        return (cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else g), k
    a, ka_ = shrink(a_gray)
    b, kb_ = shrink(b_gray)
    sift = cv2.SIFT_create(nfeatures=12000)
    ka, da = sift.detectAndCompute(a, None)
    kb, db = sift.detectAndCompute(b, None)
    if da is None or db is None or len(ka) < 20 or len(kb) < 20:
        return None
    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(db, da, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < 25:
        return None
    pb = np.float32([kb[m.queryIdx].pt for m in good]) / kb_
    pa = np.float32([ka[m.trainIdx].pt for m in good]) / ka_
    return pb, pa


def straighten(original: pathlib.Path, markup: pathlib.Path, out: pathlib.Path) -> dict | None:
    """If the markup is an angled photo of the view, warp it square onto the export's axes.

    Returns a registration dict (like `register`) for the straightened image, or None when
    the upload is already square to the view (a screenshot or a flat scan) or can't be matched.
    The straightened image covers the photo's footprint on the export, at about the photo's
    own resolution, so the AI still sees the ink at full detail.
    """
    a = cv2.imread(str(original), cv2.IMREAD_GRAYSCALE)
    b_col = cv2.imread(str(markup), cv2.IMREAD_COLOR)
    b = cv2.cvtColor(b_col, cv2.COLOR_BGR2GRAY)
    (ha, wa), (hb, wb) = a.shape, b.shape
    m = _match(a, b)
    if m is None:
        return None
    pb, pa = m
    H, inl = cv2.findHomography(pb, pa, cv2.RANSAC, 5.0, maxIters=5000, confidence=0.999)
    if H is None or int(inl.sum()) < 25:
        return None
    S, _ = cv2.estimateAffinePartial2D(pb, pa, method=cv2.RANSAC, ransacReprojThreshold=5.0)
    corners = np.float32([[0, 0], [wb, 0], [wb, hb], [0, hb]]).reshape(-1, 1, 2)
    ch = cv2.perspectiveTransform(corners, H).reshape(-1, 2)
    if S is not None:  # already square? then the plain similarity path is better
        cs = (np.c_[corners.reshape(-1, 2), np.ones(4)] @ S.T)
        if np.max(np.linalg.norm(ch - cs, axis=1)) < 0.015 * np.hypot(wa, ha):
            return None
    if not cv2.isContourConvex(ch.astype(np.float32).reshape(-1, 1, 2)):
        return None  # degenerate fit
    x0, y0 = np.clip(ch.min(0), 0, [wa, ha])
    x1, y1 = np.clip(ch.max(0), 0, [wa, ha])
    if (x1 - x0) * (y1 - y0) < 0.02 * wa * ha:
        return None
    k = min(np.sqrt((wb * hb) / ((x1 - x0) * (y1 - y0))), MAX_UPLOAD_PX / max(x1 - x0, y1 - y0))
    wr, hr = int(round(k * (x1 - x0))), int(round(k * (y1 - y0)))
    T = np.array([[k, 0, -k * x0], [0, k, -k * y0], [0, 0, 1]])
    warped = cv2.warpPerspective(b_col, T @ H, (wr, hr), flags=cv2.INTER_CUBIC,
                                 borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))
    cv2.imwrite(str(out), warped)
    # straightened-normalized -> original-normalized: a pure scale + offset
    A = [[float(wr / (k * wa)), 0.0, float(x0 * 1000 / wa)], [0.0, float(hr / (k * ha)), float(y0 * 1000 / ha)]]
    return {"method": "homography", "inliers": int(inl.sum()), "matches": len(pb), "matrix": A,
            "scale": round(float(1 / k), 3), "rotation_deg": 0.0, "straightened": True}


# ------------------------------------------------ original -> model (labels)
class LabelPoint(BaseModel):
    room_id: int
    found: bool
    y: Optional[float] = Field(None, description="label centre, 0-1000 from top")
    x: Optional[float] = Field(None, description="label centre, 0-1000 from left")


class Calibration(BaseModel):
    points: list[LabelPoint]


def locate_room_labels(original: pathlib.Path, rooms: list[dict]) -> list[LabelPoint]:
    listing = "\n".join(f"- room_id {r['id']}: name \"{r['name']}\"" +
                        (f", number \"{r['number']}\"" if r.get("number") else "") for r in rooms)
    prompt = ("This is a Revit floor plan export. Find the room tag / room label for each room below "
              "(the room name text, often with the number or area on following lines). Return the centre "
              "of the room NAME text as normalized coordinates 0-1000 (y from top, x from left). If a label "
              "is not visible, set found=false. Do not guess.\n\n" + listing)
    r = _client().models.generate_content(model=MODEL, contents=[_img(original), prompt], config=_config(Calibration))
    return r.parsed.points if r.parsed else []


def fit_calibration(model_pts, image_pts) -> dict:
    """Affine model(mm) -> original-normalized, dropping outliers (moved tags, misreads)."""
    m, i = np.asarray(model_pts, float), np.asarray(image_pts, float)
    keep = np.ones(len(m), bool)
    while True:
        coef, *_ = np.linalg.lstsq(np.c_[m[keep], np.ones(keep.sum())], i[keep], rcond=None)
        resid = np.linalg.norm(np.c_[m, np.ones(len(m))] @ coef - i, axis=1)
        worst = int(np.argmax(np.where(keep, resid, -1)))
        if resid[worst] > 12 and keep.sum() > 4:
            keep[worst] = False
        else:
            break
    return {"matrix": coef.T.tolist(), "used": int(keep.sum()), "of": len(m),
            "rms": float(np.sqrt(np.mean(resid[keep] ** 2)))}


SNAP_DEG = 3.0


def snap_dir(v):
    """Unit vector; snapped to the nearest model axis if within SNAP_DEG (calibration has slight skew)."""
    v = np.asarray(v, float) / np.linalg.norm(v)
    ang = np.degrees(np.arctan2(v[1], v[0]))
    near = round(ang / 90) * 90
    if abs(ang - near) <= SNAP_DEG:
        a = np.radians(near)
        return np.array([round(np.cos(a)), round(np.sin(a))], float)
    return v


def snap_segment(a, b):
    """Make a nearly horizontal/vertical model segment exactly orthogonal."""
    (x0, y0), (x1, y1) = a, b
    ang = np.degrees(np.arctan2(y1 - y0, x1 - x0)) % 180
    if min(ang, 180 - ang) <= SNAP_DEG:
        y0 = y1 = (y0 + y1) / 2
    elif abs(ang - 90) <= SNAP_DEG:
        x0 = x1 = (x0 + x1) / 2
    return [round(x0, 1), round(y0, 1)], [round(x1, 1), round(y1, 1)]


class Geo:
    """Composite transforms between markup-normalized coords and model mm."""

    def __init__(self, registration: dict, calibration: dict | None):
        self.R = np.array(registration["matrix"], float)          # markup -> original
        self.Ri = _affine_inv(self.R)
        self.C = np.array(calibration["matrix"], float) if calibration else None  # model -> original
        self.Ci = _affine_inv(self.C) if calibration else None

    @property
    def calibrated(self):
        return self.C is not None

    def markup_to_original(self, x, y):
        return _apply(self.R, x, y)

    def model_to_markup(self, x, y):
        return _apply(self.Ri, *_apply(self.C, x, y))

    def markup_to_model(self, x, y):
        return _apply(self.Ci, *_apply(self.R, x, y))

    def _lin(self):  # markup -> model linear part
        return self.Ci[:, :2] @ self.R[:, :2]

    def axes(self):
        """Unit model vectors for markup image-right and image-up (snapped to model axes within 3°)."""
        L = self._lin()
        return snap_dir(L @ [1.0, 0.0]), snap_dir(L @ [0.0, -1.0])

    def mirrored(self):
        """True if counter-clockwise on screen is clockwise in the model."""
        return np.linalg.det(self._lin() @ np.diag([1.0, -1.0])) < 0

    def mm_per_unit(self):
        return float(np.mean(np.linalg.svd(self._lin(), compute_uv=False)))

    def box_to_original(self, box):
        y0, x0, y1, x1 = box
        pts = [self.markup_to_original(x, y) for x in (x0, x1) for y in (y0, y1)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return [min(ys), min(xs), max(ys), max(xs)]


# ------------------------------------------------------------------- analysis
ActionKind = Literal["move", "rotate", "delete", "set_parameter", "change_type",
                     "create_wall", "place_family", "manual"]


class Action(BaseModel):
    kind: ActionKind
    element_ids: list[int] = Field(default_factory=list, description="IDs from the element table")
    move_right_mm: Optional[float] = Field(None, description="move: distance along image-right (negative = left)")
    move_up_mm: Optional[float] = Field(None, description="move: distance along image-up (negative = down)")
    angle_deg: Optional[float] = Field(None, description="rotate: counter-clockwise as seen in the image")
    parameter: Optional[str] = None
    value: Optional[str] = None
    type_name: Optional[str] = None
    family: Optional[str] = None
    start: Optional[list[float]] = Field(None, description="create_wall start [y,x] 0-1000 in the MARKED-UP image")
    end: Optional[list[float]] = Field(None, description="create_wall end [y,x] 0-1000 in the MARKED-UP image")
    point: Optional[list[float]] = Field(None, description="place_family point [y,x] 0-1000 in the MARKED-UP image")
    wall_type: Optional[str] = None
    height_mm: Optional[float] = None
    rotation_deg: Optional[float] = None
    manual_reason: Optional[str] = Field(None, description="why this needs a human (kind=manual)")


class Change(BaseModel):
    title: str
    description: str
    markup_text: Optional[str] = Field(None, description="exact transcription of the handwriting/notes")
    reading_notes: Optional[str] = Field(None, description="anything hard to read or ambiguous")
    markup_box: list[float] = Field(description="[ymin,xmin,ymax,xmax] 0-1000 in the MARKED-UP image")
    confidence: float = Field(description="0-1")
    proposed_change: Optional[str] = Field(
        None, description="exactly what you would change, as plain instructions naming each element "
                          "(name + id) and its before -> after, in model terms (no image coordinates); "
                          "for manual items, the exact change you recommend the reviewer make by hand. "
                          "Never a question.")
    action: Action


class Analysis(BaseModel):
    summary: str
    changes: list[Change]


ANALYSIS_PROMPT = """You are an architectural project assistant reviewing an architect's redline markups.

IMAGE 1 (ORIGINAL) is a clean export of the Revit view "{view}" ({view_type}{level}).
IMAGE 2 (MARKED-UP) is a screenshot of the same view with manual markups (pen or digital redlines,
clouds, arrows, strike-throughs, crosses, dimensions, sketched walls, handwritten notes). It may be
framed or scaled differently from IMAGE 1. Use IMAGE 1 only to tell markups apart from the existing
drawing: anything also in IMAGE 1 is the existing model, not a markup.

ALL coordinates you return (markup_box, start, end, point) are normalized 0-1000 [y, x] on IMAGE 2.

Find EVERY markup in IMAGE 2. For each one, describe the intended design change and propose ONE action:
- move: element_ids + move_right_mm / move_up_mm (directions as seen in IMAGE 2{dir_hint}).
- rotate: element_ids + angle_deg (counter-clockwise as seen in IMAGE 2).
- delete: element_ids.
- set_parameter: element_ids + parameter (exact Revit parameter name, e.g. "Name", "Number", "Mark",
  "Comments", "Width") + value (lengths in mm as a number string).
- change_type: element_ids + type_name (prefer a name from AVAILABLE TYPES) + family if known.
- create_wall: start/end points on IMAGE 2 + wall_type (from AVAILABLE TYPES) + height_mm. For a
  sketched wall, put the endpoints where the sketch meets existing walls.
- place_family: point on IMAGE 2 + family + type_name (unhosted families only, e.g. furniture).
- manual: anything the actions above can't do (new hosted doors/windows in walls, loading families,
  ceilings, roofs) with manual_reason. Swapping an EXISTING door or window for another type is
  change_type, not manual.

The reviewer's job is to approve or reject, not to fill in details. For every markup, including
questions and ambiguous notes, decide the most likely intent and commit to ONE concrete change:
- A question ("can this be a pocket door?") gets your recommended answer as a change (e.g. change_type
  to a pocket-door type from AVAILABLE TYPES, or, if none is loaded, a manual item that says exactly
  which door to replace with what).
- Write proposed_change as the exact instruction, never as a question to the reviewer. Note doubts
  in reading_notes and lower the confidence instead.

Reading text and dimensions:
- Transcribe each note exactly, character by character, into markup_text. Handwriting can overlap
  existing linework and dimension strings: separate the markup's ink colour from the drawing's lines.
- Take distances ONLY from the transcribed markup text (feet-inches -> mm, 1 in = 25.4 mm). If a
  digit is obscured or unclear, say so in reading_notes and lower confidence below 0.6.
- If a dimension states a target position rather than a distance, compute the distance from the
  element table and explain in description.
Only use element_ids from the ELEMENT TABLE; prefer the most specific element (e.g. the furniture
instance, not the room). A model group carries its members: list the group OR its members, never both. If you can't tie a markup to elements, use kind=manual with a concrete
proposed_change. Do not invent changes that aren't marked up.
{scale_hint}
ELEMENT TABLE (id | category | family: type | name | model bbox mm [xmin,ymin,xmax,ymax]{img_col}):
{table}

AVAILABLE TYPES (in use in this model):
{types}
"""


def element_rows(elements: list[dict], geo: Geo, region: list[float] | None = None,
                 always: set[int] = frozenset()) -> list[str]:
    """Element table rows for a prompt. With calibration, elements outside the markup image
    (or outside `region` [ymin,xmin,ymax,xmax] on it) are dropped, except ids in `always`."""
    lo_y, lo_x, hi_y, hi_x = region or (0, 0, 1000, 1000)
    rows = []
    for e in elements:
        bb = e.get("bbox")
        row = f"{e['id']} | {e['category']} | {e.get('family_type') or ''} | {e.get('name') or ''} | " + (
            "[" + ",".join(f"{v:.0f}" for v in bb) + "]" if bb else "-")
        if geo.calibrated and bb:
            pts = [geo.model_to_markup(x, y) for x in (bb[0], bb[2]) for y in (bb[1], bb[3])]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            outside = max(xs) < lo_x or min(xs) > hi_x or max(ys) < lo_y or min(ys) > hi_y
            if outside and e["id"] not in always:
                continue
            row += f" | [{min(ys):.0f},{min(xs):.0f},{max(ys):.0f},{max(xs):.0f}]"
        elif region and geo.calibrated and e["id"] not in always:
            continue
        rows.append(row)
    return rows


def geometry_hints(geo: Geo, image_name: str = "IMAGE 2") -> tuple[str, str, str]:
    """(direction hint, scale hint, image-box column label) for prompts."""
    if geo.calibrated:
        r, u = geo.axes()
        dir_hint = f"; image-right = model ({r[0]:.2f},{r[1]:.2f}), image-up = model ({u[0]:.2f},{u[1]:.2f})"
        scale_hint = f"Scale: 1 unit (of 1000) across {image_name} ~= {geo.mm_per_unit():.1f} mm.\n"
        img_col = f" | box on {image_name} [ymin,xmin,ymax,xmax] 0-1000"
        return dir_hint, scale_hint, img_col
    return "", "Scale: unknown (not a calibrated plan view).\n", ""


def analyze(original: pathlib.Path, markup: pathlib.Path, *, view: str, view_type: str, level: str | None,
            elements: list[dict], geo: Geo, types_text: str, notes: str = "") -> Analysis:
    rows = element_rows(elements, geo)
    dir_hint, scale_hint, img_col = geometry_hints(geo)
    if notes:
        scale_hint += f"\nUSER NOTES: {notes}\n"
    prompt = ANALYSIS_PROMPT.format(view=view, view_type=view_type, level=f", level {level}" if level else "",
                                    dir_hint=dir_hint, scale_hint=scale_hint, img_col=img_col,
                                    table="\n".join(rows), types=types_text or "-")
    contents = ["IMAGE 1 (ORIGINAL):", _img(original), "IMAGE 2 (MARKED-UP):", _img(markup), prompt]
    r = _client().models.generate_content(model=MODEL, contents=contents, config=_config(Analysis))
    if r.parsed is None:
        raise RuntimeError(f"Gemini returned no structured result: {(r.text or '')[:400]}")
    return r.parsed
