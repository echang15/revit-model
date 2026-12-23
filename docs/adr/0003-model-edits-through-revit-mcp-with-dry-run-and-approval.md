# ADR-0003: Model edits go through the Revit MCP: dry run, approval, one commit

- **Status:** Accepted (recorded retroactively)
- **Date:** 2026-12-15
- **Deciders:** project lead

## Context

An AI assistant edits the live Revit model through the Revit Model MCP server: built-in actions such as move, delete, set_parameter and create_wall, or `revit_execute_code` for C# scripts. Edits can be large: the Jack & Jill rework touched walls, rooms, fixtures, ceilings and electrical in one pass. Each code run asks for approval in Revit, and the project lead found many prompts disruptive. The model is not workshared, and it isn't saved automatically.

## Options considered

1. **Edit by hand in Revit, following AI instructions.** Safe, but slow, and the AI can't verify the result.
2. **Let the AI run many small scripts.** Easy to debug, but many approvals, and partial states are left behind if a step fails.
3. **Batched, all-or-nothing scripts:** inspect, dry run, show the result, then commit once.

## Decision

Every change to the model follows this sequence:

1. **Probe:** read what's needed.
2. **Dry run:** the same script, rolled back, reporting what it *would* change.
3. **Approval:** the person approves the summary.
4. **Commit:** one run, one named transaction, all-or-nothing.

Rules:

- Every script starts with a `// Purpose: <plain English> (dry run|commit)` line, and that line is also said in chat before the run.
- Model-changing scripts use one named Transaction or TransactionGroup, so the change is a single undo step. The Undo list labels it *"MCP (claude-code): Execute code"*, not with the script's name.
- The AI never saves, syncs or closes the model. Saving is the person's call.
- After a commit, the change is recorded in the redline record and/or `CHANGELOG.md`.

## Consequences

- **Good:** few approval prompts; no half-applied changes; every change can be undone in one step and is documented.
- **Bad / costs:**
  - Large scripts are harder to debug.
  - The undo label doesn't say what changed, so the written record matters.
  - Unsaved work is lost if Revit closes. This happened once, and a view had to be recreated.
- **Follow-ups:** consider a save checkpoint step that asks the person to save after each committed pass.

## Links

`DOVER_L1_REDLINES.md` §6 (working agreements), `markup_app/app.py` (preview/apply), ADR-0008, ADR-0010
