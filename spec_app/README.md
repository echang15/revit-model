# Markup → Specs

A local web app for marked-up drawings. Upload a **photo or screenshot** of a marked-up Revit view, and Gemini finds every change. Each change becomes its **own spec**. You can then:

- talk any spec through with Gemini;
- accept or dismiss the revisions it proposes;
- approve, reject or edit specs by hand;
- preview and apply **one spec, or any set of specs**, whenever you're ready.

It is the companion to `markup_app/`, which reviews all markups as one batch. Both use the same pipeline (`markup_app/pipeline.py`). Why it works this way: ADR-0012.

## Run it

1. Open the model in Revit, with the Model MCP add-in running.
2. Double-click `spec_app\run.bat`, or from the repo root run:
   ```
   .venv\Scripts\python -m uvicorn spec_app.app:app --host 127.0.0.1 --port 8766
   ```
3. Open <http://127.0.0.1:8766>.

The app reads `GEMINI_API_KEY` from `.env`.
- `GEMINI_MODEL` sets the analysis model. The default is `gemini-3.1-pro-preview`.
- `GEMINI_CHAT_MODEL` sets the conversation model. It defaults to the same model.

The app listens on this computer only.

## How it works

| Step | What happens |
|---|---|
| Upload | Pick the Revit view the markup was made on, then drop, choose or paste a PNG, JPG or WebP. Phone photos are turned upright and, if taken at an angle, **straightened** against a clean export of the view. |
| Analyze | As in `markup_app`: export the view, read its elements, align, calibrate from room labels, then Gemini lists the changes. Each change becomes spec **S1…Sn**. |
| Talk it through | Select a spec. Each message sends Gemini the full markup, a close-up of this spec's ink, the same area in the model, and the nearby elements. Ask how it read the ink, have it re-read a dimension, ask what it would touch, or tell it what to change. |
| Proposals | If you ask for a change, Gemini proposes a **revision** (shown as before → after) or a **split** into several specs. Nothing changes until you click **Accept**. |
| Review | Each spec states its **proposed change** in full. For Revit edits, *Exactly what changes in Revit* lists every edit as a sentence: element name and ID, before → after, distance and direction. These sentences are generated from the steps the app will send, not from the AI's wording. Questions and unclear notes still get a concrete recommendation. Items the app can't do (e.g. a door family that isn't loaded) say exactly what to do **by hand**. There are no fields to fill in: **Approve**, **Reject** or **Done by hand**, or tell Gemini what's wrong and accept its revised proposal. Every change goes into the spec's history. |
| Send to Revit | Only **approved** specs go to Revit. Choose how in the bar at the bottom: **One at a time** works through the approved specs in list order (or the one you have open): dry run, apply, then on to the next, each its own undo step. **Selection** shows tick boxes on approved specs, and the ticked ones go together. **All approved** sends every approved spec together. Each send is a dry run first (**Preview**), then **Apply** for exactly what passed. A group goes in as one undo step. |
| Undo | **Undo** in the bottom bar reverts the latest apply, while it is still the latest edit in Revit. Its specs go back to approved. |
| Record | Each spec is saved as `spec_app/runs/<review>/specs/Sn.md`: the markup, the change, the Revit action and steps, the conversation, and the history. Use **.md** on a spec, or **Download all specs**. |

Keyboard: <kbd>j</kbd> / <kbd>k</kbd> move to the next or previous spec. <kbd>Enter</kbd> sends a message, <kbd>Shift</kbd>+<kbd>Enter</kbd> starts a new line. Windows dictation (<kbd>Win</kbd>+<kbd>H</kbd>) works in the message box if you'd rather speak.

## Things to know

- **Check every number against the close-up.** Gemini can misread handwriting over linework. Asking it to "re-read the dimension in the close-up" often fixes this, and it did in testing.
- **Photos:** shoot the whole sheet, flat and evenly lit. The summary line says whether the photo was straightened and how many features matched. HEIC isn't supported yet; use JPEG (on iPhone, Settings > Camera > Formats > Most Compatible).
- **New walls and placed families** need a plan view with room labels, so positions can be calibrated.
- **Specs applied at different times:** after working in Revit by hand, preview again before applying.
- **What is sent to Google:** images (the markup, the view export and crops of both), the element rows near each markup, type names, and your chat messages. Never the model file (ADR-0011, ADR-0012).
- Reviews are saved in `spec_app/runs/`, which is git-ignored.
