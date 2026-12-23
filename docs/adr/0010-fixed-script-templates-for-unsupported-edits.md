# ADR-0010: Edits the MCP actions can't do use fixed script templates, never AI-written code

- **Status:** Accepted (recorded retroactively)
- **Date:** 2026-12-15
- **Deciders:** project lead

## Context

The markup app applies changes through `revit_run_actions`: move, rotate, delete, set_parameter, change_type, create_wall, place_family. Some valid edits fail there. Moving a **model group** fails with "The rotation property is not supported for the Element related to this LocationPoint." Such edits need `revit_execute_code`, which runs arbitrary C# in the model.

## Options considered

1. **Mark these edits manual.** Safe, but common markups such as "move the dining set 3'" become manual work.
2. **Let the AI write C# for each case.** Flexible, but turns an image reading into executable code. That breaks the review guarantee of ADR-0008, and a misread could become a destructive script.
3. **Fixed C# templates in the app's source code**, where only typed values are filled in: element IDs as integers, distances and angles as floats.

## Decision

Option 3. `app.py` has a fixed group move/rotate template (`GROUP_SCRIPT`). It uses `ElementTransformUtils.MoveElement`/`RotateElement` in one named transaction and runs through the same dry-run-then-apply flow. **No AI-generated text is ever inserted into code.** New unsupported edit types get a new reviewed template, not an AI fallback.

## Consequences

- **Good:**
  - Unsupported edits are possible without giving up the review guarantee.
  - Templates are code-reviewed once and reused.
- **Bad / costs:**
  - Each new edit type needs development work.
  - `revit_execute_code` may ask for an extra approval in Revit; the UI tells the reviewer to expect it.

## Links

`markup_app/app.py` (`GROUP_SCRIPT`, `_group_script`, `_send`), ADR-0003, ADR-0008
