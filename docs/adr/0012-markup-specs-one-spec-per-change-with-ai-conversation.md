# ADR-0012: Markup specs: each markup change is its own spec, talked through with Gemini and applied one to n at a time

- **Status:** Proposed
- **Date:** 2026-12-16
- **Deciders:** project lead

## Intent

> "create a web application That will allow a user to upload a photo which will then use the appropriate Google AI vision service to detect all the markup changes, similar to what we've done earlier. This time, however, I want to be able to talk through each individual proposed change as its own separate spec. That way I can do one to n different changes as I want to, or talk about any specific spec" (requested in a Claude Code session, 2026-12-16)

Outcome wanted:
- Upload a **photo** of a marked-up drawing, not only a screenshot.
- Gemini finds every change.
- Each change becomes a **separate spec** with its own conversation.
- The reviewer can apply **any subset**, from one spec to all of them, at any time.

Choices made while building it (Claude Code, 2026-12-16, not yet reviewed):
- The new app is `spec_app/`, and it runs alongside the existing `markup_app/` rather than replacing it.
- The conversation uses the same Gemini 3.1 Pro model, and can be set separately with `GEMINI_CHAT_MODEL`.
- No voice input. Windows dictation (Win+H) works in the message box, and nothing extra leaves the machine.

## Context

`markup_app` (ADR-0008) reviews all markups as one batch with one preview and one apply. In practice markups are decided at different times:
- some are clear;
- some are questions for the client;
- some need a second reading of a dimension.

The reviewer wants to settle each one separately and say why. A photo of a printed sheet is also taken at an angle, while ADR-0009's similarity registration assumes the image is square to the view.

## Options considered

1. **Keep the batch app, add a chat box for the whole review.** Small change, but the discussion of different markups gets mixed together, and changes still go in as one block.
2. **New app: one spec per change, each with its own thread, history, status and Revit preview/apply; batch any ticked subset.** More UI, but it matches how markups are decided.
3. **Hand the specs to a general chat assistant with Revit tools.** Flexible, but it gives up ADR-0008's guarantee that only reviewed, dry-run-tested, typed actions reach Revit.

## Decision

Option 2. The rules it implies:

- **Specs.** Each change from the analysis becomes spec S1…Sn. A spec has:
  - a status: open, approved, rejected, applied, or done by hand for manual items;
  - a conversation;
  - a history of every edit, with its before state;
  - an exported `specs/Sn.md` record.
- **The reviewer reviews; they don't fill in fields** (follow-up request, same day: "instead of the revit action dropdown, 'why manual' dropdown, propose exactly what you would change instead of prompting me. my job is to review."):
  - Every spec carries a concrete proposal. Questions and ambiguous notes get the AI's recommended change, never a question back. Manual items state exactly what to do by hand (`proposed_change`), not just why they are manual.
  - The spec page shows *exactly what changes in Revit* as sentences generated from the steps that will be sent: element name and ID, before → after values, distances in feet-inches and compass direction. The AI's own wording is not used for this, so the text can't drift from what Revit gets.
  - The action dropdown and field editor are gone. Corrections go through the conversation as proposals the reviewer accepts.
  - The shared step builder now blocks a spec that lists a model group together with its own members. That would move, rotate or delete them twice; the first re-analysis on 2026-12-16 proposed exactly this for the dining table.
- **Gemini proposes, the reviewer decides.** In a spec's conversation, Gemini may return a *revision* (the full revised spec) or a *split* (several specs that replace this one). Nothing changes until the reviewer clicks Accept, which is recorded in the history. Gemini's replies never claim a change was made.
- **What Gemini sees per message:**
  - the full markup image;
  - a close-up of this spec's ink;
  - the same area of the clean Revit export;
  - the spec;
  - the other specs' titles;
  - the element rows near the markup (IDs, categories, type names, bounding boxes);
  - the type list;
  - the thread so far.
- **Only approved specs go to Revit** (follow-up request, same day: "give me the options to send the approved specs to revit - one at a time, a selection, or in bulk"). The reviewer picks a send mode:
  - **One at a time:** a queue of approved specs, each dry-run and applied on its own, so each is its own undo step;
  - **Selection:** the ticked approved specs;
  - **All approved:** one dry run and one apply.

  The server refuses to dry-run or apply a spec that isn't approved. Changing a spec's status clears any preview that included it.
- **Revit, one to n specs.** **Preview** dry-runs any chosen set of specs: one spec, or every ticked spec. **Apply** is refused unless:
  - the same specs rebuild to the same steps (hash) as a successful preview;
  - none was edited since.

  Each apply is one Revit undo step (two if model groups need ADR-0010's template). Applying clears any other preview, because it was made against the old model. **Undo** reverts this review's latest apply only while it is still the latest edit in Revit.
- **Photos.** Uploads are turned upright using EXIF, capped at 4000 px, and checked for perspective:
  - If a homography to the clean export differs from a plain similarity by more than 1.5% of the image, the photo is **straightened** onto the export's axes.
  - Gemini then reads the straightened copy, and ADR-0009's affine geometry applies unchanged.
  - Otherwise the upload is treated as a screenshot, as before.
- **Shared code.** The pipeline (capture, align, calibrate, analyze, build steps, send) moved from `markup_app/app.py` into `markup_app/pipeline.py`, which both apps use, so the guard rails can't drift apart. `markup_app` behaves as before.
- **New data sent to Google:** the reviewer's chat messages, and image **crops** of the markup and the model export. Both are covered by ADR-0011's terms. No model file or documents are sent.

## Consequences

- **Good:**
  - Each markup gets its own decision trail: conversation, edits, dry runs, apply and undo, all exportable as Markdown.
  - Asked to "re-read the dimension in the close-up", Gemini corrected the known misread from ADR-0008 ("3'-0"" → "1'-6"") in the first test.
  - Clear changes can go in now while questions wait.
- **Bad / costs:**
  - Every chat message is a paid Gemini call with images, about 10 s each.
  - Specs applied at different times are previewed against a model that has since changed. The apply-time hash check catches edits to the specs, but not changes made in Revit by hand between preview and apply; re-preview after working in Revit.
  - Element IDs come from the capture at upload time. A spec that refers to an element deleted by an earlier spec fails its dry run, which is the intended outcome.
  - Straightening assumes a flat sheet. Curled paper or a partial photo can register poorly; the review page shows the inlier count.
  - HEIC photos aren't accepted until `pillow-heif` is added.
- **Follow-ups:**
  - Have the project lead review this ADR.
  - Test with a real phone photo and a running Revit model.
  - Consider a design-option check before applying creation actions (ADR-0004); the app doesn't read the active option yet.

## Implementation: MCP scripts

No model was changed. The only call that would have touched a model was a test of the app's **Preview** button on 2026-12-16. Revit wasn't running, so the call failed before reaching any model. This step list was logged after the run, copied from the app's saved review, because the app (not a hand-run script) sent it.

| # | Tool | Mode | Purpose | Job ID | Result |
|---|---|---|---|---|---|
| 1 | `revit_run_actions` | dry run | Test preview of specs S4 (delete chair 2721699) and S6 (rename room 1255570 to OFFICE) from a test review seeded with the 2026-12-15 synthetic markup | none | **failed**: "No running Revit instance with the add-in was found". Nothing ran. |

Steps as sent: [`0012/01-dry-run-test-preview-S4-S6.json`](0012/01-dry-run-test-preview-S4-S6.json).

During the same test the app also made read-only status calls (`revit_documents`) and one `revit_export_view` for a test photo upload. All of them failed for the same reason.

## Links

`spec_app/` (README, `app.py`, `specs.py`), `markup_app/pipeline.py`, `markup_app/vision.py` (`normalize_upload`, `straighten`, `element_rows`), ADR-0004, ADR-0008, ADR-0009, ADR-0010, ADR-0011
