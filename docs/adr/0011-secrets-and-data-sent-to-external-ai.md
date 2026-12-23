# ADR-0011: API keys stay in `.env`; only images go to external AI

- **Status:** Accepted (recorded retroactively)
- **Date:** 2026-12-15
- **Deciders:** project lead

## Context

Two tools call Google's Gemini API, on the paid tier:

- The walkthrough photoreal pass (ADR-0006) uses Gemini 3 Pro Image.
- The markup app (ADR-0008) uses Gemini 3.1 Pro.

Both need an API key, and both send project material off the machine. The `.rvt` model, element data and documents are sensitive. Rendered images and screenshots of plans are less so, but they are still project information.

## Options considered

1. **Key in code or config committed with the project.** Convenient, but leaks with the repository.
2. **Key in a git-ignored `.env`, read at runtime; send only what each task needs.**
3. **Only local models.** Nothing leaves the machine, but current local vision and image models are much weaker for this work.

## Decision

- The key lives in `.env` as `GEMINI_API_KEY`. `.env` is git-ignored, and `.env.example` documents the name. Tools read it at runtime and never print or log it.
- **Only images are sent:**
  - render stills for enhancement;
  - the markup screenshot and a clean view export for analysis;
  - for the markup app, an element table (IDs, categories, type names and positions within the view) and a list of available type names.
  - Never the model file or documents.
- Models are configurable: `GEMINI_MODEL` in the markup app. Any change of provider or model, or any new kind of data sent, needs a new ADR.
- Text-to-speech stays local (ADR-0007). The markup app listens on `127.0.0.1` only.

## Consequences

- **Good:** the key can't leak through the code; what leaves the machine is known and listed. That list is also given in `CHANGELOG.md` §5 for the principal architects.
- **Bad / costs:**
  - The element table sent by the markup app does reveal model structure (IDs and types).
  - Images sent to Google are covered by Google's API terms for the paid tier. Check that these meet client confidentiality requirements before using the tools on client projects.

## Links

`.env.example`, `.gitignore`, `walkthrough/enhance_stills.py`, `markup_app/vision.py`, `CHANGELOG.md` §5
