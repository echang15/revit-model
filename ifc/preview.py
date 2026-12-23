"""
Render previews of Townhouse.ifc (3D views) and floor plans from the spec.

    python ifc/preview.py            -> previews/*.png
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import matplotlib                                   # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                     # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection   # noqa: E402
import numpy as np                                  # noqa: E402
import ifcopenshell                                 # noqa: E402
import ifcopenshell.geom                            # noqa: E402
import townhouse_spec as S                          # noqa: E402

OUT = os.path.join(ROOT, "previews")
os.makedirs(OUT, exist_ok=True)
FT = 0.3048

COLORS = {
    "IfcWall": "#c9c4b8", "IfcSlab": "#b8b2a6", "IfcRoof": "#4a4a50", "IfcDoor": "#8a5a35",
    "IfcWindow": "#8fc3e0", "IfcStair": "#d8b880", "IfcFooting": "#9a9a95",
}


def load_meshes(path, skip=("IfcSpace", "IfcOpeningElement")):
    f = ifcopenshell.open(path)
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    meshes = []
    it = ifcopenshell.geom.iterator(settings, f, include=[e for e in f.by_type("IfcProduct")
                                                          if e.is_a() not in skip and e.Representation])
    if it.initialize():
        while True:
            shape = it.get()
            el = f.by_id(shape.id)
            v = np.array(shape.geometry.verts).reshape(-1, 3) / FT
            fa = np.array(shape.geometry.faces).reshape(-1, 3)
            meshes.append((el.is_a(), el.Name, v, fa))
            if not it.next():
                break
    return meshes


def render_3d(meshes, name, elev, azim, cut_z=None, hide=()):
    fig = plt.figure(figsize=(10, 10))
    ax = fig.add_subplot(111, projection="3d")
    for cls, nm, v, fa in meshes:
        if cls in hide:
            continue
        if cut_z is not None and v[:, 2].min() >= cut_z:
            continue           # drop whole elements that start above the cut
        tris = v[fa]
        alpha = 0.55 if cls == "IfcWindow" else 1.0
        pc = Poly3DCollection(tris, facecolor=COLORS.get(cls, "#cccccc"), edgecolor="#55555522",
                              linewidths=0.2, alpha=alpha)
        ax.add_collection3d(pc)
    ax.set_xlim(-10, 30)
    ax.set_ylim(-2, 42)
    ax.set_zlim(-11, 29)
    ax.set_box_aspect((40, 44, 40))
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    fig.tight_layout()
    p = os.path.join(OUT, name)
    fig.savefig(p, dpi=110)
    plt.close(fig)
    print("wrote", p)


def thickness(wtype):
    return sum(l[1] for l in S.WALL_TYPES[wtype]["layers"])


def render_plan(level_id, fname):
    import math
    fig, ax = plt.subplots(figsize=(7, 12))
    fl = [x for x in S.FLOORS if x["level"] == level_id]
    for x in fl:
        xs, ys = zip(*(x["outline"] + [x["outline"][0]]))
        ax.fill(xs, ys, color="#f3efe6", zorder=0)
    for rm in [r for r in S.ROOMS if r["level"] == level_id]:
        xs, ys = zip(*(rm["outline"] + [rm["outline"][0]]))
        ax.plot(xs, ys, color="#7aa0c0", lw=0.6, ls=":", zorder=1)
        ax.text(rm["point"][0], rm["point"][1], "%s\n%s" % (rm["name"], rm["number"]),
                ha="center", va="center", fontsize=8, zorder=5)
    for w in [w for w in S.WALLS if w["level"] == level_id]:
        (x0, y0), (x1, y1) = w["start"], w["end"]
        L = math.hypot(x1 - x0, y1 - y0)
        u = ((x1 - x0) / L, (y1 - y0) / L)
        n = (-u[1], u[0])
        t = thickness(w["type"]) / 2.0
        poly = [(x0 + n[0] * t, y0 + n[1] * t), (x1 + n[0] * t, y1 + n[1] * t),
                (x1 - n[0] * t, y1 - n[1] * t), (x0 - n[0] * t, y0 - n[1] * t)]
        xs, ys = zip(*poly)
        col = "#555555" if w.get("height") else "#222222"
        ax.fill(xs, ys, color=col, zorder=2)
    for op, c in [(d, "#c0603a") for d in S.DOORS] + [(wn, "#3a90c0") for wn in S.WINDOWS]:
        host = next(w for w in S.WALLS if w["id"] == op["host"])
        if host["level"] != level_id:
            continue
        (x0, y0), (x1, y1) = host["start"], host["end"]
        L = math.hypot(x1 - x0, y1 - y0)
        u = ((x1 - x0) / L, (y1 - y0) / L)
        ax_, ay_ = op["at"]
        hw = op["width"] / 2.0
        ax.plot([ax_ - u[0] * hw, ax_ + u[0] * hw], [ay_ - u[1] * hw, ay_ + u[1] * hw],
                color=c, lw=5, solid_capstyle="butt", zorder=3)
        ax.text(ax_, ay_, op["id"], fontsize=5, color="white", ha="center", va="center", zorder=4)
    for st in S.STAIRS:
        if st["base"] != level_id:
            continue
        n = st["risers"]
        for i in range(n):
            y = st["y_start"] + i * st["tread"]
            ax.plot([st["x0"], st["x1"]], [y, y], color="#8a6d3b", lw=0.6, zorder=3)
        ym = st["y_start"] + (n - 1) * st["tread"]
        xm = (st["x0"] + st["x1"]) / 2.0
        ax.annotate("UP", xy=(xm, ym), xytext=(xm, st["y_start"]),
                    arrowprops=dict(arrowstyle="->", color="#8a6d3b"), fontsize=7,
                    ha="center", color="#8a6d3b", zorder=4)
    ax.set_aspect("equal")
    ax.set_xlim(-2, 22)
    ax.set_ylim(42, -2)          # front (street) at the top of the sheet
    ax.set_title("%s  (el. %+.1f')  - street at top" % (S.LEVEL_BY_ID[level_id]["name"],
                                                         S.LEVEL_BY_ID[level_id]["elevation"]))
    ax.grid(True, lw=0.3, alpha=0.4)
    fig.tight_layout()
    p = os.path.join(OUT, fname)
    fig.savefig(p, dpi=110)
    plt.close(fig)
    print("wrote", p)


if __name__ == "__main__":
    meshes = load_meshes(os.path.join(ROOT, "Townhouse.ifc"))
    render_3d(meshes, "3d_front.png", elev=18, azim=-120)
    render_3d(meshes, "3d_rear.png", elev=18, azim=60)
    render_3d(meshes, "3d_cutaway_L1.png", elev=60, azim=-115, cut_z=8.5, hide=("IfcRoof",))
    for lid, fn in [("B", "plan_basement.png"), ("L1", "plan_level1.png"), ("L2", "plan_level2.png")]:
        render_plan(lid, fn)
