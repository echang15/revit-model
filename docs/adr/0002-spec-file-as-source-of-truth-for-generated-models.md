# ADR-0002: A spec file is the source of truth for generated models

- **Status:** Accepted (recorded retroactively)
- **Date:** 2026-12-15
- **Deciders:** project lead

## Context

The sample townhouse is produced in two formats: a native Revit model (`revit/build_townhouse.py`) and an IFC4 file (`ifc/generate_ifc.py`), plus preview images. If each generator held its own dimensions, the outputs would drift apart.

## Options considered

1. **Model by hand in Revit, then export IFC.** Familiar, but the design isn't reviewable as text and can't be rebuilt.
2. **Each generator hard-codes its geometry.** Fast to start, but two copies of every number.
3. **One spec file that every generator reads.**

## Decision

`townhouse_spec.py` is the single source of truth: levels, walls, floors, openings, stairs, rooms and the roof, in feet. Design changes are made there, and the Revit, IFC and preview outputs are regenerated from it.

## Consequences

- **Good:** outputs stay consistent; design changes are diffs that can be reviewed; models can be rebuilt from scratch.
- **Bad / costs:**
  - Hand edits made in Revit are lost on rebuild, unless they're also put back into the spec.
  - This approach does **not** apply to the Pacific Continental sample model, which was authored directly in Revit. There, the redline record is the reference instead.

## Links

`README.md`, `townhouse_spec.py`, `revit/build_townhouse.py`, `ifc/generate_ifc.py`
