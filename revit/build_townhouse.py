# -*- coding: utf-8 -*-
"""
Build the sample 2-story townhouse with basement as NATIVE Revit elements
(levels, plan views, wall / floor / roof types, walls, footings, floors,
gable roof, stairs, doors, windows, rooms, a 3D view and a section).

Requirements: Revit 2022 or newer (uses Floor.Create).

How to run
----------
* pyRevit:       pyrevit run revit\build_townhouse.py    (or put it in a
                 pushbutton bundle), or open it in pyRevit's RevitPythonShell.
* RevitPythonShell: Run script... -> build_townhouse.py
* Dynamo:        paste into a Python Script node (IronPython2 or CPython3).
                 Wire IN[0] = folder that contains townhouse_spec.py.
                 Dynamo builds into the ACTIVE (new, empty) project.

By default (pyRevit / RevitPythonShell) the script creates a NEW project from
Revit's default project template, builds the house in it, saves it as
Townhouse_Sample.rvt next to townhouse_spec.py and opens it.
Set TARGET = "active" below to build into the currently open project instead.

All geometry comes from townhouse_spec.py (decimal feet = Revit internal units).
"""
from __future__ import print_function

import math
import os
import sys

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")

from Autodesk.Revit.DB import (                                     # noqa: E402
    BuiltInCategory, BuiltInParameter, Color, CompoundStructure, CompoundStructureLayer,
    CurveArray, CurveLoop, DisplayStyle, Element, ElementId, ElementTypeGroup,
    FailureProcessingResult, FailureSeverity, FamilySymbol, FilteredElementCollector,
    Floor, FloorType, IFailuresPreprocessor, Level, Line, Material,
    MaterialFunctionAssignment, ModelCurveArray, Plane, RoofType, SaveAsOptions,
    ShellLayerType, SketchPlane, StairsEditScope, Transaction, UV, View3D, ViewFamily,
    ViewFamilyType, ViewPlan, ViewSection, ViewType, BoundingBoxXYZ, Transform, Wall,
    WallFoundation, WallFoundationType, WallKind, WallType, XYZ, Curve,
)
from Autodesk.Revit.DB.Architecture import StairsRun, StairsRunJustification, StairsType  # noqa: E402
from Autodesk.Revit.DB.Structure import StructuralType               # noqa: E402
from System.Collections.Generic import List                         # noqa: E402

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
TARGET = "new"            # "new" -> new project + save + open;  "active" -> current project
OUTPUT_NAME = "Townhouse_Sample.rvt"
SPEC_DIR = None           # folder with townhouse_spec.py (auto-detected when None)

# ----------------------------------------------------------------------------
# Host detection (pyRevit / RPS vs Dynamo)
# ----------------------------------------------------------------------------
IN_DYNAMO = False
try:
    UIAPP = __revit__                                     # noqa: F821  (pyRevit / RPS)
except NameError:
    clr.AddReference("RevitServices")
    from RevitServices.Persistence import DocumentManager
    from RevitServices.Transactions import TransactionManager
    TransactionManager.Instance.ForceCloseTransaction()
    UIAPP = DocumentManager.Instance.CurrentUIApplication
    IN_DYNAMO = True
    TARGET = "active"
    try:
        if IN and IN[0]:                                  # noqa: F821
            SPEC_DIR = str(IN[0])                         # noqa: F821
    except NameError:
        pass

APP = UIAPP.Application

if SPEC_DIR is None:
    try:
        SPEC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    except NameError:
        raise Exception("Set SPEC_DIR to the folder that contains townhouse_spec.py")
if SPEC_DIR not in sys.path:
    sys.path.insert(0, SPEC_DIR)

import townhouse_spec as S                                # noqa: E402
try:                                                      # pick up edits on re-runs
    reload(S)                                             # noqa: F821  (IronPython 2)
except NameError:
    import importlib
    importlib.reload(S)

LOG = []


def log(*parts):
    msg = " ".join(str(p) for p in parts)
    LOG.append(msg)
    print(msg)


# ----------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------
def ename(e):
    try:
        return Element.Name.GetValue(e)
    except Exception:
        try:
            return e.Name
        except Exception:
            return ""


def collect(doc, cls=None, cat=None, types=False):
    c = FilteredElementCollector(doc)
    if cls is not None:
        c = c.OfClass(cls)
    if cat is not None:
        c = c.OfCategory(cat)
    if types:
        c = c.WhereElementIsElementType()
    return list(c)


def xyz(p, z=0.0):
    return XYZ(float(p[0]), float(p[1]), float(z))


def curve_loop(pts, z=0.0):
    loop = CurveLoop()
    n = len(pts)
    for i in range(n):
        loop.Append(Line.CreateBound(xyz(pts[i], z), xyz(pts[(i + 1) % n], z)))
    return loop


def curve_array(pts, z=0.0, closed=True):
    arr = CurveArray()
    n = len(pts)
    for i in range(n if closed else n - 1):
        arr.Append(Line.CreateBound(xyz(pts[i], z), xyz(pts[(i + 1) % n], z)))
    return arr


def set_param(el, bip, value):
    try:
        p = el.get_Parameter(bip)
        if p is not None and not p.IsReadOnly:
            p.Set(value)
            return True
    except Exception:
        pass
    return False


def set_named(el, names, value):
    for nm in names:
        try:
            p = el.LookupParameter(nm)
            if p is not None and not p.IsReadOnly:
                p.Set(value)
                return True
        except Exception:
            pass
    return False


class Tx(object):
    """with Tx(doc, 'name'): ...  -> commits, or rolls back on error."""

    def __init__(self, doc, name):
        self.t = Transaction(doc, name)

    def __enter__(self):
        self.t.Start()
        return self.t

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.t.Commit()
        else:
            self.t.RollBack()
        return False


class WarningSwallower(IFailuresPreprocessor):
    __namespace__ = "TownhouseBuilder"            # required by pythonnet (Dynamo CPython3)

    def PreprocessFailures(self, accessor):
        for fm in list(accessor.GetFailureMessages()):
            if fm.GetSeverity() == FailureSeverity.Warning:
                accessor.DeleteWarning(fm)
        return FailureProcessingResult.Continue


def level_elev(lid):
    return S.LEVEL_BY_ID[lid]["elevation"]


def next_level_id(lid):
    ids = [l["id"] for l in S.LEVELS]
    return ids[ids.index(lid) + 1]


def wall_thickness(key):
    return sum(l[1] for l in S.WALL_TYPES[key]["layers"])


# ----------------------------------------------------------------------------
# 1. Materials and assembly types
# ----------------------------------------------------------------------------
def build_materials(doc):
    existing = dict((ename(m), m) for m in collect(doc, Material))
    ids = {}
    for name, rgb in S.MATERIALS.items():
        mname = "TH - " + name
        m = existing.get(mname)
        if m is None:
            m = doc.GetElement(Material.Create(doc, mname))
        m.Color = Color(rgb[0], rgb[1], rgb[2])
        if name == "Glass":
            m.Transparency = 60
        ids[name] = m.Id
    return ids


def compound(layers, mat_ids):
    lst = List[CompoundStructureLayer]()
    for fn, t, mat in layers:
        lst.Add(CompoundStructureLayer(float(t), getattr(MaterialFunctionAssignment, fn), mat_ids[mat]))
    cs = CompoundStructure.CreateSimpleCompoundStructure(lst)
    fns = [l[0] for l in layers]
    core = fns.index("Structure")
    cs.SetNumberOfShellLayers(ShellLayerType.Exterior, core)
    cs.SetNumberOfShellLayers(ShellLayerType.Interior, len(layers) - core - 1)
    try:
        cs.StructuralMaterialIndex = core
    except Exception:
        pass
    return cs


def dup_type(candidates, base, name):
    for c in candidates:
        if ename(c) == name:
            return c
    return base.Duplicate(name)


def build_types(doc, mat_ids):
    wall_types = [w for w in collect(doc, WallType) if w.Kind == WallKind.Basic]
    if not wall_types:
        raise Exception("No basic wall type in this project/template.")
    base_wt = wall_types[0]
    wt_ids = {}
    function_code = {"INT": 0, "EXT": 1, "PARTY": 1, "FDN": 2}
    for key, spec in S.WALL_TYPES.items():
        wt = dup_type(wall_types, base_wt, spec["name"])
        wt.SetCompoundStructure(compound(spec["layers"], mat_ids))
        set_param(wt, BuiltInParameter.FUNCTION_PARAM, function_code[key])
        if key == "PARTY":
            set_param(wt, BuiltInParameter.FIRE_RATING, "2 HR")
        wt_ids[key] = wt.Id

    floor_types = [f for f in collect(doc, FloorType) if not f.IsFoundationSlab]
    ft_ids = {}
    for key, spec in S.FLOOR_TYPES.items():
        ft = dup_type(floor_types, floor_types[0], spec["name"])
        ft.SetCompoundStructure(compound(spec["layers"], mat_ids))
        ft_ids[key] = ft.Id

    roof_types = collect(doc, RoofType)
    rt = dup_type(roof_types, roof_types[0], S.ROOF_TYPE["name"])
    rt.SetCompoundStructure(compound(S.ROOF_TYPE["layers"], mat_ids))

    wf_type = None
    wf_types = collect(doc, WallFoundationType)
    if wf_types:
        wf_type = dup_type(wf_types, wf_types[0], 'TH - Strip Footing 24" x 12"')
        set_param(wf_type, BuiltInParameter.STRUCTURAL_FOUNDATION_WIDTH, S.FOOTING["width"])
        set_param(wf_type, BuiltInParameter.STRUCTURAL_FOUNDATION_THICKNESS, S.FOOTING["depth"])
        set_param(wf_type, BuiltInParameter.STRUCTURAL_MATERIAL_PARAM, mat_ids["Concrete"])
    return wt_ids, ft_ids, rt, wf_type


# ----------------------------------------------------------------------------
# 2. Levels and views
# ----------------------------------------------------------------------------
def vft(doc, family):
    for t in collect(doc, ViewFamilyType):
        if t.ViewFamily == family:
            return t
    return None


def build_levels(doc):
    levels = collect(doc, Level)
    out = {}
    used = set()
    for spec in S.LEVELS:
        lv = None
        for l in levels:
            if l.Id.IntegerValue in used:
                continue
            if ename(l) == spec["name"] or abs(l.Elevation - spec["elevation"]) < 0.01:
                lv = l
                break
        if lv is None:
            lv = Level.Create(doc, spec["elevation"])
        lv.Elevation = spec["elevation"]
        try:
            lv.Name = spec["name"]
        except Exception:
            pass
        used.add(lv.Id.IntegerValue)
        out[spec["id"]] = lv

    plan_type = vft(doc, ViewFamily.FloorPlan)
    plans = {}
    existing = [v for v in collect(doc, ViewPlan) if not v.IsTemplate and v.GenLevel is not None
                and v.ViewType == ViewType.FloorPlan]
    for spec in S.LEVELS:
        lv = out[spec["id"]]
        view = None
        for v in existing:
            if v.GenLevel.Id == lv.Id:
                view = v
                break
        if view is None and plan_type is not None:
            view = ViewPlan.Create(doc, plan_type.Id, lv.Id)
        if view is not None:
            try:
                view.Name = spec["name"]
            except Exception:
                pass
            plans[spec["id"]] = view
    return out, plans


# ----------------------------------------------------------------------------
# 3. Walls (+ footings)
# ----------------------------------------------------------------------------
def build_walls(doc, levels, wt_ids, wf_type):
    walls = {}
    for w in S.WALLS:
        lv = levels[w["level"]]
        base_z = level_elev(w["level"])
        structural = w["type"] in ("FDN",)
        if "profile" in w:
            x = w["start"][0]
            prof = List[Curve]()
            pts = [XYZ(x, y, base_z + z) for (y, z) in w["profile"]]
            for i in range(len(pts)):
                prof.Add(Line.CreateBound(pts[i], pts[(i + 1) % len(pts)]))
            wall = Wall.Create(doc, prof, wt_ids[w["type"]], lv.Id, structural)
        else:
            line = Line.CreateBound(xyz(w["start"], base_z), xyz(w["end"], base_z))
            h = w.get("height") or (level_elev(next_level_id(w["level"])) - base_z)
            wall = Wall.Create(doc, line, wt_ids[w["type"]], lv.Id, h, 0.0, False, structural)
            if not w.get("height"):
                set_param(wall, BuiltInParameter.WALL_HEIGHT_TYPE, levels[next_level_id(w["level"])].Id)
                set_param(wall, BuiltInParameter.WALL_TOP_OFFSET, 0.0)
        set_param(wall, BuiltInParameter.ALL_MODEL_MARK, w["id"])
        walls[w["id"]] = wall
    log("walls:", len(walls))

    if wf_type is not None:
        doc.Regenerate()
        n = 0
        for w in S.WALLS:
            if w["type"] == "FDN":
                try:
                    WallFoundation.Create(doc, wf_type.Id, walls[w["id"]].Id)
                    n += 1
                except Exception as ex:
                    log("  footing skipped for", w["id"], "-", ex)
        log("strip footings:", n)
    return walls


# ----------------------------------------------------------------------------
# 4. Floors
# ----------------------------------------------------------------------------
def build_floors(doc, levels, ft_ids):
    n = 0
    for fl in S.FLOORS:
        lv = levels[fl["level"]]
        loops = List[CurveLoop]()
        loops.Add(curve_loop(fl["outline"], level_elev(fl["level"])))
        try:
            floor = Floor.Create(doc, loops, ft_ids[fl["type"]], lv.Id)
        except AttributeError:                                  # Revit < 2022
            floor = doc.Create.NewFloor(curve_array(fl["outline"], level_elev(fl["level"])),
                                        doc.GetElement(ft_ids[fl["type"]]), lv, False)
        set_param(floor, BuiltInParameter.ALL_MODEL_MARK, fl["id"])
        n += 1
    log("floors:", n)


# ----------------------------------------------------------------------------
# 5. Roof
# ----------------------------------------------------------------------------
def _set_slope(roof, mc, defines, slope):
    try:
        roof.set_DefinesSlope(mc, defines)
        if defines:
            roof.set_SlopeAngle(mc, slope)
        return
    except Exception:
        pass
    roof.DefinesSlope[mc] = defines                              # pythonnet indexer form
    if defines:
        roof.SlopeAngle[mc] = slope


def build_roof(doc, levels, roof_type):
    R = S.ROOF
    lv = levels[R["level"]]
    fp = curve_array(R["footprint"], level_elev(R["level"]))
    try:
        res = doc.Create.NewFootPrintRoof(fp, lv, roof_type)                     # IronPython
    except Exception:
        res = doc.Create.NewFootPrintRoof(fp, lv, roof_type, ModelCurveArray())  # pythonnet
    roof = res[0] if isinstance(res, tuple) else res

    profiles = roof.GetProfiles()
    for i in range(profiles.Size):
        arr = profiles.get_Item(i)
        for j in range(arr.Size):
            mc = arr.get_Item(j)
            c = mc.GeometryCurve
            p0, p1 = c.GetEndPoint(0), c.GetEndPoint(1)
            runs_along_x = abs(p0.Y - p1.Y) < 1e-6          # front / rear eave edges
            _set_slope(roof, mc, runs_along_x, R["slope"])
    set_param(roof, BuiltInParameter.ROOF_LEVEL_OFFSET_PARAM, R["base_offset"])
    log("roof: 4:12 gable, ridge el. %.2f'" % S.roof_underside_z(S.RIDGE_Y))
    return roof


# ----------------------------------------------------------------------------
# 6. Doors and windows
# ----------------------------------------------------------------------------
FAMILY_KEYWORDS = {
    "door":   ["single-flush", "single_flush", "single flush"],
    "slider": ["sliding-2", "sliding 2", "sliding_2", "sliding-two", "sliding"],
    "window": ["double-hung", "double hung", "double_hung", "fixed"],
}


def _library_roots():
    roots = []
    try:
        for v in APP.GetLibraryPaths().Values:
            roots.append(v)
    except Exception:
        pass
    roots.append(r"C:\ProgramData\Autodesk\RVT %s\Libraries" % APP.VersionNumber)
    return [r for r in roots if r and os.path.isdir(r)]


def _find_rfa(keywords, subfolder):
    hits = []
    for root in _library_roots():
        for dirpath, _dirs, files in os.walk(root):
            if subfolder.lower() not in dirpath.lower():
                continue
            for fn in files:
                low = fn.lower()
                if low.endswith(".rfa") and any(k in low for k in keywords):
                    hits.append(os.path.join(dirpath, fn))
    hits.sort(key=lambda p: (os.path.basename(p).lower().startswith("m_"), len(p)))
    return hits[0] if hits else None


def _symbols(doc, cat):
    return [s for s in collect(doc, FamilySymbol, cat)]


def _pick_symbol(doc, kind):
    cat = BuiltInCategory.OST_Windows if kind == "window" else BuiltInCategory.OST_Doors
    sub = "Windows" if kind == "window" else "Doors"
    for s in _symbols(doc, cat):
        if any(k in s.FamilyName.lower() for k in FAMILY_KEYWORDS[kind]):
            return s
    path = _find_rfa(FAMILY_KEYWORDS[kind], sub)
    if path:
        try:
            doc.LoadFamily(path)
            log("  loaded family", os.path.basename(path))
            for s in _symbols(doc, cat):
                if any(k in s.FamilyName.lower() for k in FAMILY_KEYWORDS[kind]):
                    return s
        except Exception as ex:
            log("  could not load", path, "-", ex)
    if kind == "slider":
        return _pick_symbol(doc, "door")
    syms = _symbols(doc, cat)
    return syms[0] if syms else None


def _set_size(el, w, h):
    okw = any(set_param(el, b, w) for b in (BuiltInParameter.FAMILY_WIDTH_PARAM,
                                             BuiltInParameter.DOOR_WIDTH,
                                             BuiltInParameter.WINDOW_WIDTH)) or set_named(el, ["Width", "Rough Width"], w)
    okh = any(set_param(el, b, h) for b in (BuiltInParameter.FAMILY_HEIGHT_PARAM,
                                             BuiltInParameter.DOOR_HEIGHT,
                                             BuiltInParameter.WINDOW_HEIGHT)) or set_named(el, ["Height", "Rough Height"], h)
    return okw and okh


def _sized_symbol(doc, base, w, h, cache):
    key = (base.Family.Id.IntegerValue, round(w, 4), round(h, 4))
    if key in cache:
        return cache[key]
    name = '%d" x %d"' % (round(w * 12), round(h * 12))
    sym = None
    for s in base.Family.GetFamilySymbolIds():
        s = doc.GetElement(s)
        if ename(s) == name:
            sym = s
            break
    if sym is None:
        sym = base.Duplicate(name)
    _set_size(sym, w, h)
    if not sym.IsActive:
        sym.Activate()
    cache[key] = sym
    return sym


def build_openings(doc, levels, walls):
    bases = {
        "door": _pick_symbol(doc, "door"),
        "slider": _pick_symbol(doc, "slider"),
        "window": _pick_symbol(doc, "window"),
    }
    doc.Regenerate()
    cache = {}
    placed = holes = 0
    items = [(d, "slider" if d["kind"] == "slider" else "door") for d in S.DOORS] + \
            [(w, "window") for w in S.WINDOWS]
    for spec, kind in items:
        host_spec = next(w for w in S.WALLS if w["id"] == spec["host"])
        wall = walls[spec["host"]]
        lv = levels[host_spec["level"]]
        z = level_elev(host_spec["level"])
        sill = spec.get("sill", 0.0)
        base = bases[kind]
        if base is not None:
            sym = _sized_symbol(doc, base, spec["width"], spec["height"], cache)
            inst = doc.Create.NewFamilyInstance(xyz(spec["at"], z), sym, wall, lv, StructuralType.NonStructural)
            if kind == "window":
                set_param(inst, BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM, sill)
            _set_size(inst, spec["width"], spec["height"])      # for instance-sized families
            set_param(inst, BuiltInParameter.ALL_MODEL_MARK, spec["id"])
            placed += 1
        else:
            # no door/window family available: cut a plain rectangular wall opening
            (x0, y0), (x1, y1) = host_spec["start"], host_spec["end"]
            L = math.hypot(x1 - x0, y1 - y0)
            ux, uy = (x1 - x0) / L, (y1 - y0) / L
            hw = spec["width"] / 2.0
            ax, ay = spec["at"]
            p1 = XYZ(ax - ux * hw, ay - uy * hw, z + sill)
            p2 = XYZ(ax + ux * hw, ay + uy * hw, z + sill + spec["height"])
            doc.Create.NewOpening(wall, p1, p2)
            holes += 1
    log("doors/windows placed:", placed, "| plain openings (no family found):", holes)


# ----------------------------------------------------------------------------
# 7. Stairs (StairsEditScope must run OUTSIDE a transaction)
# ----------------------------------------------------------------------------
def prepare_stair_type(doc):
    types = collect(doc, StairsType)
    if not types:
        return None
    st = dup_type(types, types[0], 'TH - Residential 7.5" max riser 10" tread')
    try:
        st.MaxRiserHeight = 8.0 / 12.0
        st.MinTreadDepth = 9.5 / 12.0
    except Exception as ex:
        log("  stair type limits not set:", ex)
    doc.SetDefaultElementTypeId(ElementTypeGroup.StairsType, st.Id)
    return st


def build_stairs(doc, levels):
    n = 0
    for st in S.STAIRS:
        try:
            scope = StairsEditScope(doc, "Stair " + st["id"])
            sid = scope.Start(levels[st["base"]].Id, levels[st["top"]].Id)
            t = Transaction(doc, "Stair run " + st["id"])
            t.Start()
            stairs = doc.GetElement(sid)
            stairs.DesiredRisersNumber = st["risers"]
            try:
                stairs.ActualTreadDepth = st["tread"]
            except Exception:
                pass
            xc = (st["x0"] + st["x1"]) / 2.0
            zb = level_elev(st["base"])
            run_len = (st["risers"] - 1) * st["tread"]
            path = Line.CreateBound(XYZ(xc, st["y_start"], zb), XYZ(xc, st["y_start"] + run_len, zb))
            run = StairsRun.CreateStraightRun(doc, sid, path, StairsRunJustification.Center)
            run.ActualRunWidth = st["x1"] - st["x0"]
            t.Commit()
            scope.Commit(WarningSwallower())
            n += 1
        except Exception as ex:
            log("  stair", st["id"], "not created -", ex)
    log("stairs:", n)


# ----------------------------------------------------------------------------
# 8. Rooms
# ----------------------------------------------------------------------------
def build_rooms(doc, levels, plans):
    for sep in S.ROOM_SEPARATIONS:
        z = level_elev(sep["level"])
        sp = SketchPlane.Create(doc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ(0, 0, z)))
        arr = CurveArray()
        arr.Append(Line.CreateBound(xyz(sep["start"], z), xyz(sep["end"], z)))
        doc.Create.NewRoomBoundaryLines(sp, arr, plans[sep["level"]])
    doc.Regenerate()
    n = 0
    for rm in S.ROOMS:
        lv = levels[rm["level"]]
        room = doc.Create.NewRoom(lv, UV(rm["point"][0], rm["point"][1]))
        room.Number = rm["number"]
        room.Name = rm["name"]
        try:
            room.UpperLimit = levels[next_level_id(rm["level"])]
            room.LimitOffset = 0.0
        except Exception:
            pass
        n += 1
    log("rooms:", n)


# ----------------------------------------------------------------------------
# 9. Views
# ----------------------------------------------------------------------------
def build_views(doc):
    t3d = vft(doc, ViewFamily.ThreeDimensional)
    if t3d is not None:
        v = View3D.CreateIsometric(doc, t3d.Id)
        try:
            v.Name = "Townhouse 3D"
        except Exception:
            pass
        v.DisplayStyle = DisplayStyle.ShadingWithEdges

    tsec = vft(doc, ViewFamily.Section)
    if tsec is not None:
        # longitudinal section at x = 4'-6", looking toward the left party wall (-X)
        tr = Transform.Identity
        tr.Origin = XYZ(4.5, S.DEPTH / 2.0, 0.0)
        tr.BasisX = XYZ.BasisY
        tr.BasisY = XYZ.BasisZ
        tr.BasisZ = XYZ.BasisX
        box = BoundingBoxXYZ()
        box.Transform = tr
        box.Min = XYZ(-S.DEPTH / 2.0 - 3.0, -11.0, -5.0)
        box.Max = XYZ(S.DEPTH / 2.0 + 3.0, 28.0, 0.0)
        sec = ViewSection.CreateSection(doc, tsec.Id, box)
        try:
            sec.Name = "Section A - Stair"
        except Exception:
            pass
    log("views: 3D + longitudinal section")


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def build(doc):
    with Tx(doc, "Townhouse - types & levels"):
        info = doc.ProjectInformation
        try:
            info.Name = "Sample Townhouse"
            info.BuildingName = "2-Story Townhouse with Basement"
        except Exception:
            pass
        mat_ids = build_materials(doc)
        wt_ids, ft_ids, roof_type, wf_type = build_types(doc, mat_ids)
        levels, plans = build_levels(doc)
        stair_type = prepare_stair_type(doc)
    log("levels:", ", ".join("%s @ %+.1f'" % (l["name"], l["elevation"]) for l in S.LEVELS))

    with Tx(doc, "Townhouse - walls"):
        walls = build_walls(doc, levels, wt_ids, wf_type)
    with Tx(doc, "Townhouse - floors"):
        build_floors(doc, levels, ft_ids)
    with Tx(doc, "Townhouse - roof"):
        build_roof(doc, levels, roof_type)
    with Tx(doc, "Townhouse - doors & windows"):
        build_openings(doc, levels, walls)
    if stair_type is not None:
        build_stairs(doc, levels)
    else:
        log("stairs skipped: no stair type in this project")
    with Tx(doc, "Townhouse - rooms"):
        build_rooms(doc, levels, plans)
    with Tx(doc, "Townhouse - views"):
        build_views(doc)


def main():
    if TARGET == "new":
        template = APP.DefaultProjectTemplate
        if template and os.path.isfile(template):
            doc = APP.NewProjectDocument(template)
            log("new project from template:", template)
        else:
            from Autodesk.Revit.DB import UnitSystem
            doc = APP.NewProjectDocument(UnitSystem.Imperial)
            log("new blank imperial project (no default template found)")
        build(doc)
        out = os.path.join(SPEC_DIR, OUTPUT_NAME)
        opts = SaveAsOptions()
        opts.OverwriteExistingFile = True
        doc.SaveAs(out, opts)
        doc.Close(False)
        UIAPP.OpenAndActivateDocument(out)
        log("saved and opened:", out)
    else:
        doc = UIAPP.ActiveUIDocument.Document
        build(doc)
        log("built into active document:", doc.Title)


main()
OUT = "\n".join(LOG)          # Dynamo output
