# Markup → Revit

A local web app that reads an architect's marked-up screenshot of a Revit view and lists the changes it asks for. After you review and approve them, it sends them to Revit through the Revit Model MCP server.

## Run it

1. Open the model in Revit, with the Model MCP add-in running.
2. Double-click `markup_app\run.bat`, or from the repo root run:
   ```
   .venv\Scripts\python -m uvicorn markup_app.app:app --host 127.0.0.1 --port 8765
   ```
3. Open <http://127.0.0.1:8765>.

The app only listens on this computer. It reads `GEMINI_API_KEY` from the repo's `.env` file, and the Revit MCP server's settings from Claude Code's config (`~/.claude.json`), so nothing is duplicated. To use a different model, set `GEMINI_MODEL`. The default is `gemini-3.1-pro-preview`.

## How a review works

| Step | What happens |
|---|---|
| 1. Upload | Pick the Revit view the screenshot came from. Then drop, choose or paste (Ctrl+V) the marked-up PNG or JPG. Optional notes go to the AI as context. |
| 2. Capture | The app exports a clean image of that view from Revit, and reads every element in it: IDs, types and positions. |
| 3. Align | OpenCV feature matching works out how the screenshot is cropped, scaled and rotated relative to the clean export. |
| 4. Calibrate | On plan views, Gemini finds the room labels. Their known model positions turn image positions into model millimetres. |
| 5. Analyze | Gemini compares the screenshot with the clean export and lists each markup: what it says, what it means, and one proposed Revit action that refers to real element IDs. |
| 6. Review | Each change is shown on both images, with a close-up of the ink. Untick or edit anything: the action, the element IDs, the distances or the values. |
| 7. Preview | A dry run in Revit. Every action is checked against the model and then rolled back. |
| 8. Apply | Allowed only after a successful preview of exactly the same changes. It commits as one undo step. **Undo in Revit** reverts it. |

## What it can change

| Markup | Revit action |
|---|---|
| "Move X 1'-6" east", an arrow with a dimension | Move. Model groups use a fixed script template, never AI-written code. Revit may ask you to approve it. |
| Rotate | Rotate |
| A cross or "remove" | Delete |
| "Rename to …", new marks, comments, sizes | Set parameter |
| "Use type …" | Change type |
| A sketched new wall | Create wall, snapped square if it's within 3° of the model axes |
| New furniture or equipment (unhosted) | Place family |
| Questions, new doors or windows (hosted), anything ambiguous | **Manual**: listed for you and never sent to Revit |

## Things to know

- **Check every number against its close-up.** Gemini can misread handwriting that overlaps the drawing's linework. In testing it read "1'-6"" written across a section marker as "3'-0"", and still reported high confidence.
- Positions (for new walls and placed families) need a **plan view with room labels**. Other views still work, but only for changes to existing elements.
- Each review is saved in `markup_app/runs/<id>/` (screenshot, clean export, element list and `session.json`), which is git-ignored.
