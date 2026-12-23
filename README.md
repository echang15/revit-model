# Markup to Specs, and a sample townhouse for Revit

Tools for getting a designer's redlines into a Revit model, with a person approving every change:

- **`spec_app/`** reads a photo or screenshot of a marked-up Revit view with Gemini. Each markup becomes its own spec that you can discuss, approve, dry-run in Revit and apply. See its [README](spec_app/README.md).
- **`markup_app/`** is the earlier version, which reviews all markups as one batch. See its [README](markup_app/README.md).
- **`townhouse_spec.py`** describes a sample townhouse, built as a native Revit model or an IFC file.
- **`walkthrough/`** has the scripts for a narrated video tour. The renders and audio aren't included.

![The demo: a marked-up Level 1 plan beside its list of specs](docs/demo.png)

## Demo

The demo in `site/` runs the review flow on the sample townhouse, in the browser. Its AI readings and replies are scripted, and it doesn't connect to Revit or Gemini.

```powershell
python tools/build_demo.py             # townhouse_spec.py -> site/model.json
python -m http.server 8000 -d site     # then open http://localhost:8000
```

To publish it:

- **GitHub Pages:** under **Settings → Pages**, set the source to **GitHub Actions**. Each push to `main` then deploys the site.
- **GitLab Pages:** push the repo to GitLab. `.gitlab-ci.yml` deploys the site from the default branch.

## Run the apps

The apps need Windows, Revit with the Model MCP add-in, and a Gemini API key.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env      # then put your key in .env
spec_app\run.bat
```

`.env` is git-ignored. Uploaded markups and conversations are saved in `spec_app/runs/` and `markup_app/runs/`, which are git-ignored too.

Some decision records mention `CHANGELOG.md` and `DOVER_L1_REDLINES.md`. Those are private project records and aren't in this repo.

## The sample townhouse

A typical 20' x 40' interior-unit townhouse: full basement, two floors above it, 3 bedrooms and 2.5 baths, about 2,400 sf including the basement.

| | |
|---|---|
| Footprint | 20'-0" x 40'-0" (800 sf / floor) |
| Levels | Basement -9'-0", Level 1 0'-0", Level 2 +10'-0", Roof (plate) +19'-0" |
| Party walls | 8" CMU, 2-hr, both sides, no side windows |
| Front / rear walls | 2x6 wood stud + sheathing + fiber-cement siding (7¼") |
| Foundation | 10" concrete walls on 24" x 12" strip footings, 4" slab on grade |
| Floors | 12" wood-joist assemblies |
| Roof | 4:12 gable, ridge parallel to street (+25'-8"), 1' front/rear overhangs, gable ends on the party walls |
| Stairs | Stacked straight runs along the left party wall: 15R @ 7.2" (basement), 16R @ 7.5" (L1→L2), 10" treads |

**Rooms**
- **Basement:** Rec Room, Stair, Storage, Mechanical
- **Level 1:** Living Room, Stair, Powder Room, Dining, Kitchen (6' sliding door to the rear yard)
- **Level 2:** Bedroom 2, Hall, Bath, Laundry, Primary Bath, Primary Bedroom

### Files

| File | What it is |
|---|---|
| `townhouse_spec.py` | Single source of truth: every level, wall, floor, opening, stair, room and the roof, in feet. Edit this to change the design. |
| `revit/build_townhouse.py` | Revit API script that builds native, editable Revit elements from the spec. |
| `Townhouse.ifc` | IFC4 model generated from the spec. Revit opens it directly. |
| `ifc/generate_ifc.py` | Regenerates `Townhouse.ifc`. |
| `ifc/preview.py` | Renders `previews/*.png` (3D views and floor plans). |

### Option A: native Revit model (recommended)

You need Revit 2022 or newer, plus one of pyRevit, RevitPythonShell or Dynamo.

- **pyRevit:** `pyrevit run revit\build_townhouse.py`, or run the script from a pushbutton.
- **RevitPythonShell:** *Run script…* → `revit/build_townhouse.py`.

The script:
1. Creates a new project from your default template.
2. Builds the model:
   - Levels and plan views.
   - Wall, floor and roof types with real layers.
   - Walls, footings and floors.
   - The gable roof and the gable-end party walls.
   - Stairs, doors and windows.
   - Rooms with numbers and names.
   - A shaded 3D view and a section through the stair.
3. Saves the model as `Townhouse_Sample.rvt` next to `townhouse_spec.py`.
4. Opens it.

To build into the project that's already open, set `TARGET = "active"` at the top of the script.

**Dynamo:** paste the script into a Python Script node. Connect `IN[0]` to a Directory Path node that points at this folder. Run it in a new, empty project.

The script looks for door and window families in this order:
1. Single-Flush, Sliding and Double-Hung/Fixed families already in the project.
2. The same families in your Revit library, which it loads.
3. If neither works, it cuts plain wall openings.

It creates sized types as needed, for example `32" x 80"`.

### Option B: open the IFC

In Revit: **File → Open → IFC** → `Townhouse.ifc`. Or use **Insert → Link IFC** to bring it in as a reference.

What the IFC contains:
- Storeys.
- Layered walls with `IsExternal`, `LoadBearing` and `FireRating` properties.
- Slabs, footings, the roof and stairs.
- Doors and windows hosted in openings.
- Named spaces.

Imported IFC geometry is less editable than native walls, so Option A gives you the better Revit model.

### Regenerating

```powershell
python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python ifc\generate_ifc.py     # -> Townhouse.ifc
.\.venv\Scripts\python ifc\preview.py          # -> previews\*.png
```

## Decisions

Why the project's tools and workflows are built the way they are is recorded as Architecture Decision Records in [`docs/adr/`](docs/adr/README.md).
