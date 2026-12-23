# ADR-0006: AI photoreal enhancement only on still holds, labelled as impressions

- **Status:** Accepted (recorded retroactively)
- **Date:** 2026-12-15
- **Deciders:** project lead (chose the "hybrid" option)

## Context

Revit's Realistic renders look flat. An image-to-image AI model (Google Gemini 3 Pro Image) can make them look photographic. But it renders each image independently, so a moving camera would flicker, and it **invents things**. In the first pass it added a stone countertop, trees in the courtyard, and a window and glass screen in the bath.

## Options considered

1. **Keep pure Revit renders.** Faithful, but dated-looking.
2. **AI-enhance every frame.** Photoreal, but flickers between frames, costs about 600 API calls, and makes it impossible to check fidelity frame by frame.
3. **Hybrid:**
   - The moving parts stay as Revit renders.
   - Only the 11 room holds are AI-enhanced, cross-fading in from and back out to the Revit render.
   - Every enhanced still is checked against the model by eye and regenerated if it adds or changes design content.
4. **A full rendering pipeline** (Enscape, V-Ray, Twinmotion). Best quality, but a new licence and toolchain.

## Decision

Option 3. The enhancement prompt forbids adding, removing or moving anything, and forbids changing material types. Room-specific notes pin down known problem areas. Every output is reviewed side by side with its Revit render before use.

## Consequences

- **Good:**
  - Photoreal room views at low cost: 11 images, about 20 s each.
  - No flicker, because motion stays in Revit.
  - Each AI image is visibly bracketed by the real render.
- **Bad / costs:**
  - AI stills are **artist's impressions, not documentation**. They must be labelled as such in anything sent to clients or the principal architects.
  - The prompt reduces invention but doesn't eliminate it, so the human check is mandatory.
  - Images are sent to an external service (ADR-0011).
- **Follow-ups:** if photoreal output becomes a regular deliverable, revisit option 4.

## Links

`walkthrough/enhance_stills.py`, `walkthrough/assemble.py` (`hold_clip`), ADR-0011
