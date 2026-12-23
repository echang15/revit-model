# Project notes for AI assistants

## Architecture Decision Records

- Read `docs/adr/README.md` and the relevant ADRs before changing how tools touch the Revit model, call external services, or render and assemble outputs.
- Follow the accepted ADRs. To go against one, propose a **new** ADR that supersedes it, and get the project lead's approval. Never edit an accepted ADR's content; only its status line changes when it is superseded.
- When a session makes a significant decision (a new tool or service, a new kind of model edit, new data sent off the machine, a workflow rule), draft an ADR from `docs/adr/template.md` with **Status: Proposed** and add it to the index.
- Every new ADR records:
  - **Intent:** the request, quoted verbatim with who asked and when, plus the outcome wanted and any choices made along the way.
  - **Implementation: MCP scripts:** every Revit MCP call that carried out the decision, in order, including probes, dry runs and failed runs. For each: tool, mode, `// Purpose:` line, job ID and result receipt (committed or rolled back; elements added, modified or deleted).
- How to log the scripts:
  - Log the exact code as sent: `revit_execute_code` bodies and `revit_run_actions` step lists.
  - Before running a script, save it to `docs/adr/NNNN/NN-<dry-run|commit>-<name>.cs` (or `.json`) and send that same text, so the log can't drift from what ran.
  - Scripts of about 60 lines or fewer may be inlined in the ADR instead.
  - Never put secrets in logged scripts.
- Building design decisions (how a redline is resolved) go in the redline record, e.g. `DOVER_L1_REDLINES.md`, not in ADRs.

## Records to keep current

- `CHANGELOG.md`: every model change and deliverable, for the principal architects. Say who or what made each change and on whose decision.
- `DOVER_L1_REDLINES.md`: per-markup decisions, as-built details and open items for The Dover.
