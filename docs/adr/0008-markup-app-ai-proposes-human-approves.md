# ADR-0008: Markup app: AI proposes, a person approves, Revit dry-runs first

- **Status:** Accepted (recorded retroactively)
- **Date:** 2026-12-15
- **Deciders:** project lead

## Context

Architects send marked-up screenshots of Revit views. The markup app (`markup_app/`) uses a vision model to read them and turn them into Revit edits. Vision models misread handwriting. In testing, Gemini read "1'-6"" written across a section marker as "3'-0"", with 0.95 confidence. Some markups are questions or judgment calls, not edits.

## Options considered

1. **Fully automatic:** apply whatever the AI reads. Fastest, but one misread dimension silently changes the model.
2. **AI reads, a person re-types every change into Revit.** Safe, but most of the time saved is lost.
3. **AI proposes, a person reviews and edits, Revit dry-runs, then the person applies.**

## Decision

Option 3, enforced in code:

- The AI produces a list of proposed changes. Each has the quoted markup text, a confidence, reading notes, a box on the screenshot, and one structured action using real element IDs.
- The reviewer sees each change on both images, with a **close-up of the ink**, and can untick it or edit its action, IDs, distances or values.
- Changes the AI can't or shouldn't do are marked **manual**: questions, hosted doors and windows, anything ambiguous. They are never sent to Revit.
- **Preview** runs everything in Revit as a dry run and stores a hash of the exact steps.
- **Apply** is refused unless the hash of what's being applied matches a successful preview. It commits as one undo step, and the UI offers undo.
- The app listens on `127.0.0.1` only.

## Consequences

- **Good:** no change reaches the model without a person seeing it and Revit validating it. A misread is caught at the close-up, not after the fact.
- **Bad / costs:**
  - Review takes real attention, especially for dimensions.
  - Only one reviewer at a time, on the machine running Revit.
- **Follow-ups:** track misread rates on real markups; consider asking the AI to re-read low-confidence dimensions from a zoomed crop.

## Links

`markup_app/README.md`, `markup_app/app.py` (`preview`, `apply`, `build_steps`), `markup_app/vision.py`, ADR-0003, ADR-0009, ADR-0010
