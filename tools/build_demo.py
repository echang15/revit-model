"""Write site/model.json, the data behind the web demo, from townhouse_spec.py.

    python tools/build_demo.py

Standard library only, so CI can run it without installing anything.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import townhouse_spec as S  # noqa: E402


def thickness(t):
    return sum(layer[1] for layer in t["layers"])


model = {
    "width": S.WIDTH,
    "depth": S.DEPTH,
    "levels": S.LEVELS,
    "wallTypes": {k: {"name": t["name"], "thickness": thickness(t)} for k, t in S.WALL_TYPES.items()},
    "floorTypes": {k: {"name": t["name"], "thickness": thickness(t)} for k, t in S.FLOOR_TYPES.items()},
    "walls": S.WALLS,
    "floors": S.FLOORS,
    "roof": {"ridgeY": S.RIDGE_Y, "base": S.ROOF_BASE, "slope": S.ROOF_SLOPE,
             "overhang": S.ROOF_OVERHANG, "thickness": S.ROOF["thickness"]},
    "stairs": S.STAIRS,
    "doors": S.DOORS,
    "windows": S.WINDOWS,
    "rooms": S.ROOMS,
    "separations": S.ROOM_SEPARATIONS,
}


def tidy(v):
    if isinstance(v, float):
        return round(v, 5)
    if isinstance(v, dict):
        return {k: tidy(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [tidy(x) for x in v]
    return v


out = ROOT / "site" / "model.json"
out.write_text(json.dumps(tidy(model), separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
print(f"wrote {out.relative_to(ROOT)} ({out.stat().st_size} bytes)")
