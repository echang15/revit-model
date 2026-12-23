# ADR-0005: Walkthroughs are rendered from a scripted camera, not Revit's Walkthrough tool

- **Status:** Accepted (recorded retroactively)
- **Date:** 2026-12-15
- **Deciders:** project lead (chose this option over manual walkthrough authoring)

## Context

The project wanted a narrated video tour of The Dover, with pauses long enough for narration in each room. Revit's Walkthrough tool can't be created or driven through the API. Per-view design-option visibility also isn't exposed (ADR-0004).

## Options considered

1. **Revit's Walkthrough tool, authored by hand.** Native, but manual path editing, and nothing could be automated or timed to narration.
2. **Export to a game engine or visualisation tool.** Better visuals, but a new toolchain and an export step on every design change.
3. **A scripted camera:**
   - Duplicate an existing Dover camera view, since it already shows the right design option.
   - Plan a route in Python through room stops and doorways (`walkthrough/plan_path.py`).
   - In Revit, set the camera for each frame and export an image.
   - Assemble the video with ffmpeg, timing each hold to its narration.

## Decision

Option 3. Settings:

- The dedicated view *WT_Dover Walkthrough Camera* has a Realistic style, no silhouettes and an 80° horizontal field of view.
- Doors on the route, room separation lines and stray model lines are hidden **in that view only**.
- `assemble.py` times each room's hold to its narration, plus lead and tail time.

## Consequences

- **Good:**
  - Re-rendering after a design change is one script run (about 10 minutes for 600 frames).
  - Timing follows the narration automatically.
  - The design itself isn't changed; only one view is.
- **Bad / costs:**
  - Visual quality is limited to Revit's Realistic style (see ADR-0006).
  - The route is hard-coded in model coordinates, so it must be re-planned when rooms move. After the Jack & Jill rework, the route passes through a deleted door and the Bedroom 3 stop stands in the bath doorway.
  - Hidden doors make close-up shots near doorways misleading. Shots taken inside a room must show the doors again.
  - The view is lost if the model isn't saved.

## Links

`walkthrough/plan_path.py`, `walkthrough/assemble.py`, ADR-0004, ADR-0006
