"""Turn the Revit room stills into photoreal versions with Gemini image editing.

Reads frames/still_*.png, writes frames/photoreal/still_*.png at the same size.
Skips stills whose photoreal version is newer than the source.
The API key is read from ../.env (GEMINI_API_KEY) and never printed.

Usage: python enhance_stills.py [room_name ...]   (default: all stills)
"""
import base64, io, json, pathlib, sys, time, urllib.error, urllib.request
from PIL import Image

HERE = pathlib.Path(__file__).parent
SRC = HERE / "frames"
DST = SRC / "photoreal"
MODEL = "gemini-3-pro-image"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

PROMPT = """Re-render this architectural 3D viewport image as a photorealistic interior
architectural photograph of the same room, as if shot on a full-frame camera with a
wide-angle lens in soft natural daylight.

Keep EXACTLY: the camera position, angle and field of view; every wall, ceiling,
arch, opening, door, window and their positions and sizes; every piece of furniture,
fixture, appliance and light fitting, in the same place, size and shape; and the
colour of each surface (for example the purple-blue cabinets stay that colour).
Do not add, remove or move anything. No people, no text, no watermark, no
extra decor, plants, trees or artwork that is not already there. Never add windows,
doors or openings; where the image shows a plain wall, keep a plain wall.
Keep every finish and material as designed: the same colour AND the same material
type (for example, countertops that look like pale solid surface stay pale solid
surface, not stone; painted cabinets stay the same paint colour).

Improve only the rendering: realistic material textures (wood grain on doors and
trim, painted plaster walls, stone or tile floors, fabric, metal, glass), physically
plausible global illumination and soft bounce light, contact shadows and ambient
occlusion, realistic window light and glass reflections, gentle exposure balance so
interiors are bright and airy, natural colour grading. Outdoors, make sky, grass and
paving look like a real photograph.{extra}"""

EXTRA = {
    "07_courtyard": " This is an outdoor courtyard, not an interior: photograph it as exterior architectural "
                    "photography. Keep the background exactly as shown: no added trees, shrubs or buildings.",
    "03_kitchen": " The island and counters are pale lavender-grey solid surface; keep them that colour and finish.",
}


def api_key():
    env = HERE.parent / ".env"
    for line in env.read_text().splitlines():
        if line.startswith("GEMINI_API_KEY="):
            return line.split("=", 1)[1].strip()
    sys.exit("GEMINI_API_KEY not found in .env")


def enhance(src: pathlib.Path, dst: pathlib.Path, key: str):
    im = Image.open(src).convert("RGB")
    size = im.size
    buf = io.BytesIO(); im.save(buf, "PNG")
    room = src.stem.replace("still_", "")
    body = {
        "contents": [{"parts": [
            {"text": PROMPT.format(extra=EXTRA.get(room, ""))},
            {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(buf.getvalue()).decode()}},
        ]}],
        "generationConfig": {"responseModalities": ["IMAGE"],
                             "imageConfig": {"aspectRatio": "16:9", "imageSize": "2K"}},
    }
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                resp = json.load(r)
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            if e.code in (429, 500, 503) and attempt < 3:
                time.sleep(10 * (attempt + 1)); continue
            raise SystemExit(f"{room}: HTTP {e.code} {msg}")
    for part in resp["candidates"][0]["content"]["parts"]:
        data = part.get("inlineData") or part.get("inline_data")
        if data:
            out = Image.open(io.BytesIO(base64.b64decode(data["data"]))).convert("RGB")
            out = out.resize(size, Image.LANCZOS)
            dst.parent.mkdir(exist_ok=True)
            out.save(dst)
            return
    raise SystemExit(f"{room}: no image returned: {json.dumps(resp)[:300]}")


def main():
    key = api_key()
    wanted = set(sys.argv[1:])
    for src in sorted(SRC.glob("still_*.png")):
        room = src.stem.replace("still_", "")
        if wanted and room not in wanted:
            continue
        dst = DST / src.name
        if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime and not wanted:
            print(f"{room:<22} up to date"); continue
        t = time.time()
        enhance(src, dst, key)
        print(f"{room:<22} done in {time.time() - t:.0f}s")


if __name__ == "__main__":
    main()
