# ADR-0013: Claude Code carries out the specs the app can't send, through the Revit MCP

- **Status:** Proposed
- **Date:** 2026-12-16
- **Deciders:** project lead
- **Supersedes:** in part, ADR-0008's rule that manual items are done by hand. ADR-0008 still governs the apps: they never send manual items.

## Intent

> "i dont want to do any of these by hand. i want you to make the changes for me via the mcp server. i dont want to make the manual changes myself." (user, 2026-12-16)

> "yesterday was just a test. ignore all of that. pretend it never happened. i wanted a fresh set to test everything though" (user, 2026-12-16)

Earlier the same day:

> "propose exactly what you would change instead of prompting me. my job is to review." (user, 2026-12-16)

Outcome wanted:

- Every markup in the 2:38 PM photo review (session `20261216-143859-5a46`, 11 specs plus the markups the analysis missed) is carried out in the model by Claude Code.
- The user only reviews: approve or reject an exact proposal per spec.
- This is a fresh run on the unmodified Autodesk sample. The 15 Dec work is to be ignored.

## Context

- The spec app (ADR-0012) sends only the fixed action kinds (move, rotate, delete, set parameter, change type, place, wall). It never runs AI-written code (ADR-0010).
- Most real redlines need more: new walls, ceilings, floors, new types, elevations and tags. All 11 specs in this review came back as *manual*.
- `revit_execute_code` can do these edits. Its code is written by Claude Code in the session, not by the app, so the app's rules don't cover it.
- The Revit API can't switch the active design option (ADR-0004). Dover elements can only be edited while The Dover is the active option, and Main-model elements only while the Main Model is active. So the work splits into two passes, and the user switches the option between them.

## Options considered

1. **The user does manual specs by hand (ADR-0008 as written).** Safe, but the user has refused this.
2. **Teach the app more action kinds.** Right in the long run, but it is slow, and each new kind needs its own template and review.
3. **Claude Code writes and runs the scripts through the MCP, one dry run and one commit per pass, after the user approves exact proposals.** This is what was asked for. The cost is that scripts are written per job, so the dry run and the logged code are the controls.

## Decision

Option 3. For specs the app can't send:

- Claude Code writes an exact proposal on the spec: element ids, types, coordinates in mm, and what is deleted. The app shows it as "Claude Code makes this through the Revit MCP" (`executor: "claude"`), and the app itself never sends it.
- Nothing is committed until the user approves the spec. Then the order is: a read-only probe if needed, a dry run whose receipt is checked against the proposal, and one commit per design-option pass, each with its own named undo entry.
- Each script checks the active design option first and aborts if it is wrong (ADR-0004).
- Every script is saved under `docs/adr/0013/` before it is sent, and logged below.
- The model is never saved over the sample in Program Files. Saving is a separate step and needs confirmation.

## Consequences

- **Good:** the reviewer never edits Revit by hand. Every change has a logged script, a dry-run receipt and its own undo entry.
- **Bad / costs:** scripts are written per job, so mistakes are possible. The dry run and the reviewer's approval are the safeguards. Main-model changes, such as the Primary Bedroom ceiling and the bedroom wing, appear in all three design options.
- **Follow-ups:**
  - Fold the common patterns into fixed app templates: new type from a duplicate, sloped ceiling, new wall, elevation, wall tags.
  - Find out why photo registration fell back to identity for IMG_0601.

## Implementation: MCP scripts

| # | Tool | Mode | Purpose line | Job ID | Result |
|---|---|---|---|---|---|
| 1 | `revit_execute_code` | dry run (read-only) | `// Purpose: Read-only probe for the 2026-12-16 markup specs: active design option, L1 walls, floor/ceiling/roof/door/window types, Primary Bedroom roof clearance (dry run)` | `1860197dcfc14dd28c2c2b1cbbf8b00b` | rolled back; 0 added / 0 modified / 0 deleted. Active option: Main Model. |
| 2 | `revit_execute_code` | dry run (read-only) | `// Purpose: Read-only probe 2 for the 2026-12-16 markup specs: type parameters (doors 101, windows W01/W04/W17), Dover roof underside over the Primary Bedroom, room extents, elevation views, glass materials, door hosts (dry run)` | `ef4adfdaf7654df784b4060553ce0030` | rolled back; 0 / 0 / 0 |

Scripts, exactly as sent:

- [01-dry-run-probe-model-for-specs.cs](0013/01-dry-run-probe-model-for-specs.cs)
- [02-dry-run-probe-types-roof-rooms.cs](0013/02-dry-run-probe-types-roof-rooms.cs)

Runs 3 and later (the dry runs and commits for Pass B, Main Model, and Pass A, The Dover) are added after the user approves the specs.

## Links

- ADR-0003, ADR-0004, ADR-0008, ADR-0010, ADR-0012
- `spec_app/` (`executor: "claude"`, `POST /api/sessions/{sid}/specs` for missed markups)
- Review session `spec_app/runs/20261216-143859-5a46/`
