# -*- coding: utf-8 -*-
"""
Single source of truth for the sample townhouse.

Typical US interior-unit rowhouse / townhouse:
  * 20'-0" wide x 40'-0" deep footprint (800 sf per floor, ~2,400 sf incl. basement)
  * Full basement (9'-0" floor-to-floor), Level 1 (10'-0"), Level 2 (9'-0" to plate)
  * 8" CMU party walls on both sides (no side windows), 2x6 wood-stud front/rear walls
  * 10" cast-in-place concrete foundation walls on 24" x 12" strip footings
  * 4:12 gable roof, ridge parallel to the street, 1'-0" front/rear overhangs
  * 3 BR / 2.5 BA: rec room + storage + mechanical in basement,
    living / powder / dining / kitchen on L1, 2 bedrooms + hall bath + laundry on L2
    (primary bedroom with its own bath at the rear)

Coordinates are in decimal FEET (Revit's internal unit).
Origin = front-left exterior corner at Level 1.  +X runs across the front
(street) facade, +Y runs from the front facade toward the rear yard.

Wall points are wall CENTERLINES. Exterior walls are listed clockwise
(seen from above) so that Revit puts the exterior face outside.

Must stay IronPython 2.7 compatible (pyRevit / RevitPythonShell): no f-strings,
always use float literals for division.
"""

def inch(v):
    return v / 12.0


# --------------------------------------------------------------------------
# Overall dimensions / thicknesses
# --------------------------------------------------------------------------
WIDTH = 20.0
DEPTH = 40.0

T_FDN = inch(10.0)      # foundation wall
T_PARTY = inch(8.0)     # party wall (CMU)
T_EXT = inch(7.25)      # front / rear wall (siding + sheathing + 2x6 + gyp)
T_INT = inch(4.5)       # interior partition (gyp + 2x4 + gyp)

# Above-grade centerlines
XL = T_PARTY / 2.0              # left party wall
XR = WIDTH - T_PARTY / 2.0      # right party wall
YF = T_EXT / 2.0                # front wall
YR = DEPTH - T_EXT / 2.0        # rear wall

# Above-grade interior faces
IXL = T_PARTY
IXR = WIDTH - T_PARTY
IYF = T_EXT
IYR = DEPTH - T_EXT

# Foundation centerlines / interior faces
FX0 = T_FDN / 2.0
FX1 = WIDTH - T_FDN / 2.0
FY0 = T_FDN / 2.0
FY1 = DEPTH - T_FDN / 2.0
FIX0 = T_FDN
FIX1 = WIDTH - T_FDN
FIY0 = T_FDN
FIY1 = DEPTH - T_FDN

# Stair strip along the left party wall
SX = 4.0 + T_INT / 2.0          # stair-side partition centerline (face at 4'-0")
STAIR_EDGE = 4.0

# --------------------------------------------------------------------------
# Levels
# --------------------------------------------------------------------------
LEVELS = [
    {"id": "B",  "name": "Basement", "elevation": -9.0},
    {"id": "L1", "name": "Level 1",  "elevation": 0.0},
    {"id": "L2", "name": "Level 2",  "elevation": 10.0},
    {"id": "RF", "name": "Roof",     "elevation": 19.0},
]
LEVEL_BY_ID = dict((l["id"], l) for l in LEVELS)

GRADE_ELEVATION = -2.5          # finished grade (for reference / IFC site)

# --------------------------------------------------------------------------
# Materials (name -> RGB) and assembly types
# Layers: (function, thickness_ft, material). First layer = exterior side.
# Functions map to Revit MaterialFunctionAssignment names.
# --------------------------------------------------------------------------
MATERIALS = {
    "Concrete":               (170, 170, 165),
    "Concrete Masonry Units": (150, 150, 150),
    "Fiber Cement Siding":    (96, 118, 140),
    "Plywood Sheathing":      (205, 170, 110),
    "Wood Stud":              (220, 190, 140),
    "Gypsum Board":           (240, 240, 235),
    "Wood Subfloor":          (200, 160, 110),
    "Wood Joists":            (210, 175, 120),
    "Asphalt Shingles":       (60, 60, 65),
    "Roof Framing":           (210, 175, 120),
    "Glass":                  (150, 200, 230),
    "Door Wood":              (150, 95, 55),
}

WALL_TYPES = {
    "FDN": {
        "name": 'TH - Foundation 10" Concrete',
        "layers": [("Structure", T_FDN, "Concrete")],
    },
    "PARTY": {
        "name": 'TH - Party Wall 8" CMU (2-hr)',
        "layers": [("Structure", T_PARTY, "Concrete Masonry Units")],
    },
    "EXT": {
        "name": 'TH - Exterior 2x6 Wood Stud + Siding',
        "layers": [
            ("Finish1",   inch(0.75), "Fiber Cement Siding"),
            ("Substrate", inch(0.5),  "Plywood Sheathing"),
            ("Structure", inch(5.5),  "Wood Stud"),
            ("Finish2",   inch(0.5),  "Gypsum Board"),
        ],
    },
    "INT": {
        "name": 'TH - Interior 2x4 Partition',
        "layers": [
            ("Finish1",   inch(0.5), "Gypsum Board"),
            ("Structure", inch(3.5), "Wood Stud"),
            ("Finish2",   inch(0.5), "Gypsum Board"),
        ],
    },
}

FLOOR_TYPES = {
    "SOG": {
        "name": 'TH - Slab on Grade 4"',
        "layers": [("Structure", inch(4.0), "Concrete")],
    },
    "WOOD": {
        "name": 'TH - Wood Joist Floor 12"',
        "layers": [
            ("Finish1",   inch(0.75),  "Wood Subfloor"),
            ("Structure", inch(11.25), "Wood Joists"),
        ],
    },
}

ROOF_TYPE = {
    "name": 'TH - Wood Rafter Roof 10"',
    "layers": [
        ("Finish1",   inch(0.5), "Asphalt Shingles"),
        ("Structure", inch(9.5), "Roof Framing"),
    ],
}

FOOTING = {"width": 2.0, "depth": 1.0}      # under every FDN wall

# --------------------------------------------------------------------------
# Walls
#   height None  -> up to the next level
#   profile      -> list of (along_ft, z_above_level_ft) for gable walls
# --------------------------------------------------------------------------
ROOF_SLOPE = 4.0 / 12.0
ROOF_OVERHANG = 1.0
RIDGE_Y = DEPTH / 2.0
ROOF_BASE = LEVEL_BY_ID["RF"]["elevation"]


def roof_underside_z(y):
    """Underside of roof (absolute elevation) at plan position y.
    The roof bears at elevation ROOF_BASE on the exterior face of the
    front/rear walls (y = 0 and y = DEPTH) and drops below it at the overhangs."""
    run = RIDGE_Y - abs(y - RIDGE_Y)
    return ROOF_BASE + run * ROOF_SLOPE


def _gable_profile(level_elev):
    """Party-wall gable profile on Level 2, expressed along the wall (start = YR)."""
    # Right party wall runs rear->front, left runs front->rear; we give the
    # profile in absolute Y and let the builders map it.
    pts = [
        (YF, 0.0),
        (YR, 0.0),
        (YR, roof_underside_z(YR) - level_elev),
        (RIDGE_Y, roof_underside_z(RIDGE_Y) - level_elev),
        (YF, roof_underside_z(YF) - level_elev),
    ]
    return pts


L2_ELEV = LEVEL_BY_ID["L2"]["elevation"]

WALLS = [
    # ---------------- Basement ----------------
    {"id": "B-FRONT", "level": "B", "type": "FDN", "start": (FX1, FY0), "end": (FX0, FY0)},
    {"id": "B-LEFT",  "level": "B", "type": "FDN", "start": (FX0, FY0), "end": (FX0, FY1)},
    {"id": "B-REAR",  "level": "B", "type": "FDN", "start": (FX0, FY1), "end": (FX1, FY1)},
    {"id": "B-RIGHT", "level": "B", "type": "FDN", "start": (FX1, FY1), "end": (FX1, FY0)},
    {"id": "B-STAIR", "level": "B", "type": "INT", "start": (SX, 15.0), "end": (SX, 27.1875)},
    {"id": "B-REARPART", "level": "B", "type": "INT", "start": (FX0, 27.1875), "end": (FX1, 27.1875)},
    {"id": "B-MECH",  "level": "B", "type": "INT", "start": (11.0, 27.1875), "end": (11.0, FY1)},

    # ---------------- Level 1 ----------------
    {"id": "L1-FRONT", "level": "L1", "type": "EXT",   "start": (XR, YF), "end": (XL, YF)},
    {"id": "L1-LEFT",  "level": "L1", "type": "PARTY", "start": (XL, YF), "end": (XL, YR)},
    {"id": "L1-REAR",  "level": "L1", "type": "EXT",   "start": (XL, YR), "end": (XR, YR)},
    {"id": "L1-RIGHT", "level": "L1", "type": "PARTY", "start": (XR, YR), "end": (XR, YF)},
    {"id": "L1-STAIR", "level": "L1", "type": "INT", "start": (SX, 13.8125), "end": (SX, 27.0)},
    {"id": "L1-PWD-F", "level": "L1", "type": "INT", "start": (SX, 13.8125), "end": (9.0, 13.8125)},
    {"id": "L1-PWD-E", "level": "L1", "type": "INT", "start": (9.0, 13.8125), "end": (9.0, 19.0)},
    {"id": "L1-PWD-R", "level": "L1", "type": "INT", "start": (9.0, 19.0), "end": (SX, 19.0)},

    # ---------------- Level 2 ----------------
    {"id": "L2-FRONT", "level": "L2", "type": "EXT",   "start": (XR, YF), "end": (XL, YF)},
    {"id": "L2-LEFT",  "level": "L2", "type": "PARTY", "start": (XL, YF), "end": (XL, YR),
     "profile": _gable_profile(L2_ELEV)},
    {"id": "L2-REAR",  "level": "L2", "type": "EXT",   "start": (XL, YR), "end": (XR, YR)},
    {"id": "L2-RIGHT", "level": "L2", "type": "PARTY", "start": (XR, YR), "end": (XR, YF),
     "profile": _gable_profile(L2_ELEV)},
    {"id": "L2-GUARD-F", "level": "L2", "type": "INT", "start": (XL, 14.3125), "end": (SX, 14.3125), "height": 3.5},
    {"id": "L2-GUARD-S", "level": "L2", "type": "INT", "start": (SX, 14.3125), "end": (SX, 27.0), "height": 3.5},
    {"id": "L2-BED2",  "level": "L2", "type": "INT", "start": (XL, 12.6875), "end": (XR, 12.6875)},
    {"id": "L2-HALL-E", "level": "L2", "type": "INT", "start": (8.0625, 12.6875), "end": (8.0625, 29.875)},
    {"id": "L2-BATH-R", "level": "L2", "type": "INT", "start": (8.0625, 19.1875), "end": (XR, 19.1875)},
    {"id": "L2-LAUN-E", "level": "L2", "type": "INT", "start": (13.1875, 19.1875), "end": (13.1875, 29.875)},
    {"id": "L2-PRIM",  "level": "L2", "type": "INT", "start": (XL, 29.875), "end": (XR, 29.875)},
]

# --------------------------------------------------------------------------
# Floors (top of floor at level; polygons are counter-clockwise, feet)
# The L1/L2 polygons are notched for the stair openings.
# --------------------------------------------------------------------------
FLOORS = [
    {"id": "F-B", "level": "B", "type": "SOG",
     "outline": [(FIX0, FIY0), (FIX1, FIY0), (FIX1, FIY1), (FIX0, FIY1)]},
    {"id": "F-L1", "level": "L1", "type": "WOOD",
     "outline": [(IXL, IYF), (IXR, IYF), (IXR, IYR), (IXL, IYR),
                 (IXL, 27.0), (STAIR_EDGE, 27.0), (STAIR_EDGE, 16.0), (IXL, 16.0)]},
    {"id": "F-L2", "level": "L2", "type": "WOOD",
     "outline": [(IXL, IYF), (IXR, IYF), (IXR, IYR), (IXL, IYR),
                 (IXL, 27.0), (STAIR_EDGE, 27.0), (STAIR_EDGE, 14.5), (IXL, 14.5)]},
]

# --------------------------------------------------------------------------
# Roof: footprint with slope-defining front & rear edges
# --------------------------------------------------------------------------
ROOF = {
    "level": "RF",
    "footprint": [(0.0, -ROOF_OVERHANG), (WIDTH, -ROOF_OVERHANG),
                  (WIDTH, DEPTH + ROOF_OVERHANG), (0.0, DEPTH + ROOF_OVERHANG)],
    # indices of footprint edges (i -> i+1) that define slope
    "sloped_edges": [0, 2],
    "slope": ROOF_SLOPE,
    # the footprint sits at the overhang edge, so drop the roof base there to
    # keep the underside at ROOF_BASE over the wall face
    "base_offset": -ROOF_OVERHANG * ROOF_SLOPE,
    "thickness": inch(10.0),
}

# --------------------------------------------------------------------------
# Stairs (straight runs climbing toward +Y, i.e. toward the rear)
# --------------------------------------------------------------------------
STAIRS = [
    {"id": "ST-B", "base": "B", "top": "L1", "risers": 15, "tread": inch(10.0),
     "x0": FIX0, "x1": STAIR_EDGE, "y_start": 27.0 - 14 * inch(10.0)},
    {"id": "ST-1", "base": "L1", "top": "L2", "risers": 16, "tread": inch(10.0),
     "x0": IXL, "x1": STAIR_EDGE, "y_start": 14.5},
]

# --------------------------------------------------------------------------
# Doors & windows: center point on the host wall centerline.
# sill = height of bottom above host level.
# --------------------------------------------------------------------------
DOOR_H = inch(80.0)

DOORS = [
    {"id": "D001", "host": "B-REARPART", "at": (7.5, 27.1875),  "width": inch(32), "height": DOOR_H, "kind": "single"},
    {"id": "D002", "host": "B-REARPART", "at": (15.0, 27.1875), "width": inch(32), "height": DOOR_H, "kind": "single"},
    {"id": "D101", "host": "L1-FRONT",   "at": (2.75, YF),      "width": inch(36), "height": DOOR_H, "kind": "entry"},
    {"id": "D102", "host": "L1-REAR",    "at": (13.0, YR),      "width": 6.0,      "height": DOOR_H, "kind": "slider"},
    {"id": "D103", "host": "L1-PWD-E",   "at": (9.0, 16.5),     "width": inch(28), "height": DOOR_H, "kind": "single"},
    {"id": "D201", "host": "L2-BED2",    "at": (6.125, 12.6875), "width": inch(32), "height": DOOR_H, "kind": "single"},
    {"id": "D202", "host": "L2-HALL-E",  "at": (8.0625, 16.0),  "width": inch(30), "height": DOOR_H, "kind": "single"},
    {"id": "D203", "host": "L2-HALL-E",  "at": (8.0625, 24.5),  "width": inch(30), "height": DOOR_H, "kind": "single"},
    {"id": "D204", "host": "L2-PRIM",    "at": (6.0, 29.875),   "width": inch(32), "height": DOOR_H, "kind": "single"},
    {"id": "D205", "host": "L2-PRIM",    "at": (16.25, 29.875), "width": inch(30), "height": DOOR_H, "kind": "single"},
]

WINDOWS = [
    # basement hoppers (head at -0'-9" i.e. just under the sill plate; window wells)
    {"id": "W001", "host": "B-FRONT", "at": (6.0, FY0),  "width": 3.0, "height": 1.5, "sill": 6.75},
    {"id": "W002", "host": "B-FRONT", "at": (14.0, FY0), "width": 3.0, "height": 1.5, "sill": 6.75},
    {"id": "W003", "host": "B-REAR",  "at": (6.0, FY1),  "width": 3.0, "height": 1.5, "sill": 6.75},
    {"id": "W004", "host": "B-REAR",  "at": (15.0, FY1), "width": 3.0, "height": 1.5, "sill": 6.75},
    # level 1
    {"id": "W101", "host": "L1-FRONT", "at": (9.5, YF),  "width": 3.0, "height": 5.0, "sill": 2.5},
    {"id": "W102", "host": "L1-FRONT", "at": (15.0, YF), "width": 3.0, "height": 5.0, "sill": 2.5},
    {"id": "W103", "host": "L1-REAR",  "at": (5.0, YR),  "width": 3.0, "height": 3.5, "sill": 3.5},
    # level 2
    {"id": "W201", "host": "L2-FRONT", "at": (5.5, YF),  "width": 3.0, "height": 5.0, "sill": 2.5},
    {"id": "W202", "host": "L2-FRONT", "at": (14.5, YF), "width": 3.0, "height": 5.0, "sill": 2.5},
    {"id": "W203", "host": "L2-REAR",  "at": (5.5, YR),  "width": 3.0, "height": 5.0, "sill": 2.5},
    {"id": "W204", "host": "L2-REAR",  "at": (14.5, YR), "width": 3.0, "height": 5.0, "sill": 2.5},
]

# --------------------------------------------------------------------------
# Rooms: number, name, level, a point inside (for Revit) and a polygon (IFC)
# --------------------------------------------------------------------------
ROOMS = [
    {"number": "001", "name": "Rec Room", "level": "B", "point": (11.0, 12.0),
     "outline": [(FIX0, FIY0), (FIX1, FIY0), (FIX1, 27.0), (SX + T_INT / 2, 27.0),
                 (SX + T_INT / 2, 15.0), (FIX0, 15.0)]},
    {"number": "002", "name": "Stair", "level": "B", "point": (2.4, 21.0),
     "outline": [(FIX0, 15.0), (STAIR_EDGE, 15.0), (STAIR_EDGE, 27.0), (FIX0, 27.0)]},
    {"number": "003", "name": "Storage", "level": "B", "point": (6.0, 33.0),
     "outline": [(FIX0, 27.375), (10.8125, 27.375), (10.8125, FIY1), (FIX0, FIY1)]},
    {"number": "004", "name": "Mechanical", "level": "B", "point": (15.0, 33.0),
     "outline": [(11.1875, 27.375), (FIX1, 27.375), (FIX1, FIY1), (11.1875, FIY1)]},

    {"number": "101", "name": "Living Room", "level": "L1", "point": (10.0, 7.0),
     "outline": [(IXL, IYF), (IXR, IYF), (IXR, 13.625), (IXL, 13.625)]},
    {"number": "102", "name": "Stair", "level": "L1", "point": (2.3, 20.0),
     "outline": [(IXL, 13.8125), (STAIR_EDGE, 13.8125), (STAIR_EDGE, 27.0), (IXL, 27.0)]},
    {"number": "103", "name": "Powder Room", "level": "L1", "point": (6.6, 16.4),
     "outline": [(4.375, 14.0), (8.8125, 14.0), (8.8125, 18.8125), (4.375, 18.8125)]},
    {"number": "104", "name": "Dining", "level": "L1", "point": (14.0, 20.0),
     "outline": [(4.375, 19.1875), (9.1875, 19.1875), (9.1875, 13.8125), (IXR, 13.8125),
                 (IXR, 27.0), (4.375, 27.0)]},
    {"number": "105", "name": "Kitchen", "level": "L1", "point": (10.0, 33.0),
     "outline": [(IXL, 27.0), (IXR, 27.0), (IXR, IYR), (IXL, IYR)]},

    {"number": "201", "name": "Bedroom 2", "level": "L2", "point": (10.0, 6.5),
     "outline": [(IXL, IYF), (IXR, IYF), (IXR, 12.5), (IXL, 12.5)]},
    {"number": "202", "name": "Hall", "level": "L2", "point": (6.0, 22.0),
     "outline": [(IXL, 12.875), (7.875, 12.875), (7.875, 29.6875), (IXL, 29.6875),
                 (IXL, 27.0), (STAIR_EDGE, 27.0), (STAIR_EDGE, 14.5), (IXL, 14.5)]},
    {"number": "203", "name": "Bath", "level": "L2", "point": (13.5, 16.0),
     "outline": [(8.25, 12.875), (IXR, 12.875), (IXR, 19.0), (8.25, 19.0)]},
    {"number": "204", "name": "Laundry", "level": "L2", "point": (10.5, 24.5),
     "outline": [(8.25, 19.375), (13.0, 19.375), (13.0, 29.6875), (8.25, 29.6875)]},
    {"number": "205", "name": "Primary Bath", "level": "L2", "point": (16.25, 24.5),
     "outline": [(13.375, 19.375), (IXR, 19.375), (IXR, 29.6875), (13.375, 29.6875)]},
    {"number": "206", "name": "Primary Bedroom", "level": "L2", "point": (10.0, 35.0),
     "outline": [(IXL, 30.0625), (IXR, 30.0625), (IXR, IYR), (IXL, IYR)]},
]

# Room separation lines (Revit) where open-plan rooms meet
ROOM_SEPARATIONS = [
    {"level": "B",  "start": (FX0, 15.0), "end": (SX, 15.0)},
    {"level": "L1", "start": (XL, 13.8125), "end": (SX, 13.8125)},
    {"level": "L1", "start": (9.0, 13.8125), "end": (XR, 13.8125)},
    {"level": "L1", "start": (XL, 27.0), "end": (XR, 27.0)},
]
