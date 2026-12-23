"""
Generate Townhouse.ifc (IFC4, metres) from townhouse_spec.py.

    python ifc/generate_ifc.py [output.ifc]

Open the result in Revit with File > Open > IFC (or Insert > Link IFC).
"""
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import ifcopenshell                    # noqa: E402
import ifcopenshell.guid               # noqa: E402
import townhouse_spec as S             # noqa: E402

FT = 0.3048


def m(v):
    return float(v) * FT


f = ifcopenshell.file(schema="IFC4")


def guid():
    return ifcopenshell.guid.new()


# ---------------------------------------------------------------- basics
def P3(x, y, z):
    return f.createIfcCartesianPoint((float(x), float(y), float(z)))


def P2(x, y):
    return f.createIfcCartesianPoint((float(x), float(y)))


def D3(x, y, z):
    return f.createIfcDirection((float(x), float(y), float(z)))


def axis3(o=(0, 0, 0), z=(0, 0, 1), x=(1, 0, 0)):
    return f.createIfcAxis2Placement3D(P3(*o), D3(*z), D3(*x))


def local_placement(rel_to, o=(0, 0, 0), z=(0, 0, 1), x=(1, 0, 0)):
    return f.createIfcLocalPlacement(rel_to, axis3(o, z, x))


# ---------------------------------------------------------------- header / units / contexts
units = f.createIfcUnitAssignment([
    f.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE"),
    f.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE"),
    f.createIfcSIUnit(None, "VOLUMEUNIT", None, "CUBIC_METRE"),
    f.createIfcSIUnit(None, "PLANEANGLEUNIT", None, "RADIAN"),
])
model_ctx = f.createIfcGeometricRepresentationContext(
    None, "Model", 3, 1.0e-5, axis3(), f.createIfcDirection((0.0, 1.0)))
body_ctx = f.createIfcGeometricRepresentationSubContext(
    "Body", "Model", None, None, None, None, model_ctx, None, "MODEL_VIEW", None)

project = f.createIfcProject(guid(), None, "Sample Townhouse", "2-story townhouse with basement",
                             None, None, None, [model_ctx], units)

site_pl = local_placement(None)
site = f.createIfcSite(guid(), None, "Site", None, None, site_pl, None, None, "ELEMENT",
                       None, None, m(S.GRADE_ELEVATION), None, None)
bldg_pl = local_placement(site_pl)
building = f.createIfcBuilding(guid(), None, "Townhouse", "20' x 40' interior unit",
                               None, bldg_pl, None, None, "ELEMENT", None, None, None)


def aggregate(parent, children):
    f.createIfcRelAggregates(guid(), None, None, None, parent, children)


aggregate(project, [site])
aggregate(site, [building])

storeys = {}
storey_pl = {}
for lv in S.LEVELS:
    pl = local_placement(bldg_pl, (0, 0, m(lv["elevation"])))
    st = f.createIfcBuildingStorey(guid(), None, lv["name"], None, None, pl, None, None,
                                   "ELEMENT", m(lv["elevation"]))
    storeys[lv["id"]] = st
    storey_pl[lv["id"]] = pl
aggregate(building, [storeys[l["id"]] for l in S.LEVELS])

contained = dict((k, []) for k in storeys)


def contain(level_id, el):
    contained[level_id].append(el)


# ---------------------------------------------------------------- materials & styles
materials = {}
styles = {}
for name, rgb in S.MATERIALS.items():
    mat = f.createIfcMaterial(name, None, None)
    materials[name] = mat
    col = f.createIfcColourRgb(None, rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    transp = 0.6 if name == "Glass" else 0.0
    st = f.createIfcSurfaceStyle(name, "BOTH", [f.createIfcSurfaceStyleShading(col, transp)])
    styles[name] = st
    # material appearance so importers can pick up a colour
    rep = f.createIfcStyledRepresentation(model_ctx, None, None,
                                          [f.createIfcStyledItem(None, [st], None)])
    f.createIfcMaterialDefinitionRepresentation(None, None, [rep], mat)


def style(item, mat_name):
    f.createIfcStyledItem(item, [styles[mat_name]], None)


def layer_set(type_def, name):
    layers = [f.createIfcMaterialLayer(materials[mat], m(t), None, fn, None, None, None)
              for (fn, t, mat) in type_def["layers"]]
    return f.createIfcMaterialLayerSet(layers, name, None)


wall_layersets = dict((k, layer_set(v, v["name"])) for k, v in S.WALL_TYPES.items())
floor_layersets = dict((k, layer_set(v, v["name"])) for k, v in S.FLOOR_TYPES.items())
roof_layerset = layer_set(S.ROOF_TYPE, S.ROOF_TYPE["name"])

mat_assoc = {}


def associate(el, relating):
    mat_assoc.setdefault(relating, []).append(el)


def psets(el, name, props):
    vals = []
    for k, v in props.items():
        if isinstance(v, bool):
            nv = f.createIfcBoolean(v)
        elif isinstance(v, (int, float)):
            nv = f.createIfcReal(float(v))
        else:
            nv = f.createIfcLabel(str(v))
        vals.append(f.createIfcPropertySingleValue(k, None, nv, None))
    ps = f.createIfcPropertySet(guid(), None, name, None, vals)
    f.createIfcRelDefinesByProperties(guid(), None, None, None, [el], ps)


# ---------------------------------------------------------------- geometry helpers (feet in, metres out)
def polyline(pts_ft):
    pts = [P2(m(x), m(y)) for (x, y) in pts_ft]
    return f.createIfcPolyline(pts + [pts[0]])


def extrusion(profile_ft, depth_ft, position, mat_name=None):
    prof = f.createIfcArbitraryClosedProfileDef("AREA", None, polyline(profile_ft))
    solid = f.createIfcExtrudedAreaSolid(prof, position, D3(0, 0, 1), m(depth_ft))
    if mat_name:
        style(solid, mat_name)
    return solid


def body(items):
    rep = f.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", items)
    return f.createIfcProductDefinitionShape(None, None, [rep])


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def level_elev(lid):
    return S.LEVEL_BY_ID[lid]["elevation"]


def next_level(lid):
    ids = [l["id"] for l in S.LEVELS]
    return ids[ids.index(lid) + 1]


def close(a, b, tol=1e-6):
    return abs(a[0] - b[0]) < tol and abs(a[1] - b[1]) < tol


def thickness(wtype):
    return sum(l[1] for l in S.WALL_TYPES[wtype]["layers"])


# ---------------------------------------------------------------- walls
wall_by_id = {}
wall_frame = {}   # id -> (placement, u, t, length, start)


def end_extension(w, pt):
    """Extend a wall end at an L-corner by half the other wall's thickness."""
    ext = 0.0
    for o in S.WALLS:
        if o is w or o["level"] != w["level"]:
            continue
        if close(o["start"], pt) or close(o["end"], pt):
            ext = max(ext, thickness(o["type"]) / 2.0)
    return ext


for w in S.WALLS:
    (x0, y0), (x1, y1) = w["start"], w["end"]
    L = math.hypot(x1 - x0, y1 - y0)
    u = ((x1 - x0) / L, (y1 - y0) / L)
    t = thickness(w["type"])
    lid = w["level"]
    h = w.get("height") or (level_elev(next_level(lid)) - level_elev(lid))

    pl = local_placement(storey_pl[lid], (m(x0), m(y0), 0.0), (0, 0, 1), (u[0], u[1], 0))
    mat_face = S.WALL_TYPES[w["type"]]["layers"][0][2]

    if "profile" in w:
        # gable wall: profile (along, z) in the wall's vertical plane, extruded through t
        prof = []
        for (yy, zz) in w["profile"]:
            # gable walls run along Y: distance of (x0, yy) from the wall start
            along = (yy - y0) * u[1]
            prof.append((along, zz))
        pos = axis3((0.0, m(t / 2.0), 0.0), (0, -1, 0), (1, 0, 0))
        solid = extrusion(prof, t, pos, mat_face)
    else:
        e0 = end_extension(w, w["start"])
        e1 = end_extension(w, w["end"])
        solid = extrusion(rect(-e0, -t / 2.0, L + e1, t / 2.0), h, axis3(), mat_face)

    is_ext = w["type"] in ("EXT", "PARTY", "FDN")
    wall = f.createIfcWall(guid(), None, w["id"], S.WALL_TYPES[w["type"]]["name"], None, pl,
                           body([solid]), w["id"], "SOLIDWALL" if w["type"] != "INT" else "PARTITIONING")
    usage = f.createIfcMaterialLayerSetUsage(wall_layersets[w["type"]], "AXIS2", "POSITIVE", m(-t / 2.0), None)
    associate(wall, usage)
    psets(wall, "Pset_WallCommon", {
        "IsExternal": is_ext and w["type"] != "PARTY",
        "LoadBearing": w["type"] in ("FDN", "PARTY", "EXT"),
        "FireRating": "2 HR" if w["type"] == "PARTY" else "",
        "Reference": S.WALL_TYPES[w["type"]]["name"],
    })
    contain(lid, wall)
    wall_by_id[w["id"]] = wall
    wall_frame[w["id"]] = (pl, u, t, L, (x0, y0))

    # strip footing under foundation walls
    if w["type"] == "FDN":
        fw, fd = S.FOOTING["width"], S.FOOTING["depth"]
        e0 = fw / 2.0 if end_extension(w, w["start"]) else 0.0
        e1 = fw / 2.0 if end_extension(w, w["end"]) else 0.0
        fsolid = extrusion(rect(-e0, -fw / 2.0, L + e1, fw / 2.0), fd,
                           axis3((0, 0, m(-fd))), "Concrete")
        fpl = local_placement(storey_pl[lid], (m(x0), m(y0), 0.0), (0, 0, 1), (u[0], u[1], 0))
        footing = f.createIfcFooting(guid(), None, "Footing " + w["id"], '24" x 12" strip footing',
                                     None, fpl, body([fsolid]), None, "STRIP_FOOTING")
        associate(footing, materials["Concrete"])
        contain(lid, footing)


# ---------------------------------------------------------------- doors & windows
def make_opening(spec, is_door):
    w = next(x for x in S.WALLS if x["id"] == spec["host"])
    wall = wall_by_id[spec["host"]]
    wpl, u, t, L, (x0, y0) = wall_frame[spec["host"]]
    ax, ay = spec["at"]
    a = (ax - x0) * u[0] + (ay - y0) * u[1]
    wd, ht = spec["width"], spec["height"]
    sill = 0.0 if is_door else spec["sill"]
    lid = w["level"]

    # opening (void) in wall-local coordinates
    opl = local_placement(wpl, (m(a - wd / 2.0), 0.0, m(sill)))
    osolid = extrusion(rect(0, -t / 2.0 - 0.1, wd, t / 2.0 + 0.1), ht, axis3())
    opening = f.createIfcOpeningElement(guid(), None, "Opening " + spec["id"], None, None, opl,
                                        body([osolid]), None, "OPENING")
    f.createIfcRelVoidsElement(guid(), None, None, None, wall, opening)

    # filling element: frame/leaf as thin boxes centred in the wall
    fpl = local_placement(opl)
    items = []
    if is_door:
        if spec["kind"] == "slider":
            items.append(extrusion(rect(0, -0.05, wd, 0.05), ht, axis3(), "Glass"))
            items.append(extrusion(rect(0, -0.12, 0.25, 0.12), ht, axis3(), "Door Wood"))
            items.append(extrusion(rect(wd - 0.25, -0.12, wd, 0.12), ht, axis3(), "Door Wood"))
            items.append(extrusion(rect(wd / 2 - 0.1, -0.12, wd / 2 + 0.1, 0.12), ht, axis3(), "Door Wood"))
        else:
            items.append(extrusion(rect(0, -0.07, wd, 0.07), ht, axis3(), "Door Wood"))
        el = f.createIfcDoor(guid(), None, spec["id"], spec["kind"], None, fpl, body(items), spec["id"],
                             m(ht), m(wd), "DOOR",
                             "DOUBLE_DOOR_SLIDING" if spec["kind"] == "slider" else "SINGLE_SWING_LEFT", None)
    else:
        fr = 0.2
        items.append(extrusion(rect(0, -0.1, wd, 0.1), fr, axis3(), "Door Wood"))
        items.append(extrusion(rect(0, -0.1, wd, 0.1), fr, axis3((0, 0, m(ht - fr))), "Door Wood"))
        items.append(extrusion(rect(0, -0.1, fr, 0.1), ht, axis3(), "Door Wood"))
        items.append(extrusion(rect(wd - fr, -0.1, wd, 0.1), ht, axis3(), "Door Wood"))
        items.append(extrusion(rect(fr, -0.02, wd - fr, 0.02), ht - 2 * fr, axis3((0, 0, m(fr))), "Glass"))
        el = f.createIfcWindow(guid(), None, spec["id"], None, None, fpl, body(items), spec["id"],
                               m(ht), m(wd), "WINDOW", "SINGLE_PANEL", None)
    f.createIfcRelFillsElement(guid(), None, None, None, opening, el)
    contain(lid, el)


for d in S.DOORS:
    make_opening(d, True)
for wn in S.WINDOWS:
    make_opening(wn, False)

# ---------------------------------------------------------------- floors
for fl in S.FLOORS:
    t = sum(l[1] for l in S.FLOOR_TYPES[fl["type"]]["layers"])
    pl = local_placement(storey_pl[fl["level"]])
    solid = extrusion(fl["outline"], t, axis3((0, 0, m(-t))),
                      S.FLOOR_TYPES[fl["type"]]["layers"][0][2])
    slab = f.createIfcSlab(guid(), None, fl["id"], S.FLOOR_TYPES[fl["type"]]["name"], None, pl,
                           body([solid]), fl["id"], "BASESLAB" if fl["type"] == "SOG" else "FLOOR")
    associate(slab, f.createIfcMaterialLayerSetUsage(floor_layersets[fl["type"]], "AXIS3", "NEGATIVE", 0.0, None))
    contain(fl["level"], slab)

# ---------------------------------------------------------------- roof
R = S.ROOF
rt = R["thickness"]
tv = rt * math.sqrt(1.0 + R["slope"] ** 2)       # vertical thickness of sloped slab
base = level_elev(R["level"])
y_front = -S.ROOF_OVERHANG
y_rear = S.DEPTH + S.ROOF_OVERHANG


def zr(y):
    return S.roof_underside_z(y) - base


roof_pl = local_placement(storey_pl[R["level"]])
# profile in (Y, Z), extruded along +X across the full width
roof_pos = axis3((0, 0, 0), (1, 0, 0), (0, 1, 0))
front = [(y_front, zr(y_front)), (S.RIDGE_Y, zr(S.RIDGE_Y)),
         (S.RIDGE_Y, zr(S.RIDGE_Y) + tv), (y_front, zr(y_front) + tv)]
rear = [(S.RIDGE_Y, zr(S.RIDGE_Y)), (y_rear, zr(y_rear)),
        (y_rear, zr(y_rear) + tv), (S.RIDGE_Y, zr(S.RIDGE_Y) + tv)]
roof_items = [extrusion(front, S.WIDTH, roof_pos, "Asphalt Shingles"),
              extrusion(rear, S.WIDTH, roof_pos, "Asphalt Shingles")]
roof = f.createIfcRoof(guid(), None, "Roof", '4:12 gable, ' + S.ROOF_TYPE["name"], None, roof_pl,
                       body(roof_items), None, "GABLE_ROOF")
associate(roof, roof_layerset)
contain(R["level"], roof)

# ---------------------------------------------------------------- stairs
for st in S.STAIRS:
    z_rise = level_elev(st["top"]) - level_elev(st["base"])
    n = st["risers"]
    R_ = z_rise / n
    T_ = st["tread"]
    y0 = st["y_start"]
    pts = [(y0, 0.0)]
    y, z = y0, 0.0
    for i in range(n):
        z += R_
        pts.append((y, z))
        if i < n - 1:
            y += T_
            pts.append((y, z))
    y_end = y
    pts.append((y_end, z - 2 * R_))
    pts.append((y0 + T_, 0.0))
    pos = axis3((m(st["x0"]), 0, 0), (1, 0, 0), (0, 1, 0))
    solid = extrusion(pts, st["x1"] - st["x0"], pos, "Wood Stud")
    pl = local_placement(storey_pl[st["base"]])
    stair = f.createIfcStair(guid(), None, st["id"],
                             "%d risers @ %.2f\", %d treads @ %.0f\"" % (n, R_ * 12, n - 1, T_ * 12),
                             None, pl, body([solid]), st["id"], "STRAIGHT_RUN_STAIR")
    psets(stair, "Pset_StairCommon", {"NumberOfRiser": n, "NumberOfTreads": n - 1,
                                      "RiserHeight": m(R_), "TreadLength": m(T_)})
    associate(stair, materials["Wood Stud"])
    contain(st["base"], stair)

# ---------------------------------------------------------------- spaces
spaces_by_level = {}
for rm in S.ROOMS:
    lid = rm["level"]
    nxt = next_level(lid)
    clear = level_elev(nxt) - level_elev(lid)
    if nxt in ("L1", "L2"):
        clear -= 1.0                      # floor structure above
    pl = local_placement(storey_pl[lid])
    solid = extrusion(rm["outline"], clear, axis3())
    sp = f.createIfcSpace(guid(), None, rm["number"], None, None, pl, body([solid]),
                          rm["name"], "ELEMENT", "SPACE", None)
    spaces_by_level.setdefault(lid, []).append(sp)
for lid, sps in spaces_by_level.items():
    aggregate(storeys[lid], sps)

# ---------------------------------------------------------------- relationships
for lid, els in contained.items():
    if els:
        f.createIfcRelContainedInSpatialStructure(guid(), None, None, None, els, storeys[lid])
for relating, els in mat_assoc.items():
    f.createIfcRelAssociatesMaterial(guid(), None, None, None, els, relating)

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "Townhouse.ifc")
try:
    hdr = f.header
    hdr.file_name.name = os.path.basename(out)
    hdr.file_name.time_stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
    hdr.file_description.description = ("ViewDefinition [ReferenceView_V1.2]",)
except Exception as exc:          # header API differs between ifcopenshell versions
    print("note: header not customised:", exc)
f.write(out)
print("wrote", out, "-", len(list(f)), "entities")
