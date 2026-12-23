# Architecture Decision Records (ADRs)

An ADR is a short note that records **one significant decision**: the situation that forced it, what was chosen, what else was considered, and what it costs. ADRs are kept with the code, numbered, and never rewritten. When a decision changes, a new ADR *supersedes* the old one, so the history stays readable.

The format follows Michael Nygard's original ADR proposal, with the "options considered" section from MADR.

## When to write one

Write an ADR when a choice is **hard or costly to reverse**, or when someone later would ask *"why is it like this?"* For example:

- How tools touch the Revit model: which API, which safeguards, and who approves.
- Choosing or changing an external service or AI model, or deciding what data may be sent to it.
- A workflow rule everyone must follow, such as how model edits are reviewed.
- A technique that looks odd without its backstory, such as moving model groups through a fixed script template.

Don't write one for routine changes, bug fixes, or anything a code comment explains better.

**Design decisions about the building**, such as how to resolve a redline item, belong in the project's redline record (`DOVER_L1_REDLINES.md`), not here. ADRs here cover **how we work and build tools**.

## How to add one

1. Copy `template.md` to `NNNN-short-title.md`, using the next free number.
2. Fill it in, with **Status: Proposed**. Keep the reasoning to about one page.
   - Always record the **Intent**: what was asked for, quoted, and what outcome was wanted.
   - If the decision was carried out in the Revit model, record **every MCP script** under *Implementation: MCP scripts*, with its purpose line, mode (dry run or commit), job ID and result. Use the exact code as sent: inline if short, otherwise in `docs/adr/NNNN/`. Include failed runs too: they show what was tried.
3. Have it reviewed by the project lead. Then set **Accepted** (or **Rejected**) and the date.
4. Add it to the index below.
5. To change a decision, write a new ADR with `Supersedes: ADR-NNNN`. In the old ADR, change **only** its status line, to `Superseded by ADR-MMMM`.

Statuses: **Proposed** → **Accepted** | **Rejected**, and later **Deprecated** or **Superseded by ADR-NNNN**.

## Index

| ADR | Title | Status |
|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-spec-file-as-source-of-truth-for-generated-models.md) | A spec file is the source of truth for generated models | Accepted (retroactive) |
| [0003](0003-model-edits-through-revit-mcp-with-dry-run-and-approval.md) | Model edits go through the Revit MCP: dry run, approval, one commit | Accepted (retroactive) |
| [0004](0004-scripts-check-active-design-option.md) | Scripts check the active design option and stop if it's wrong | Accepted (retroactive) |
| [0005](0005-scripted-camera-walkthrough.md) | Walkthroughs are rendered from a scripted camera, not Revit's Walkthrough tool | Accepted (retroactive) |
| [0006](0006-ai-image-enhancement-only-on-still-holds.md) | AI photoreal enhancement only on still holds, labelled as impressions | Accepted (retroactive) |
| [0007](0007-local-text-to-speech-for-narration.md) | Narration is generated locally with Voicebox | Accepted (retroactive) |
| [0008](0008-markup-app-ai-proposes-human-approves.md) | Markup app: AI proposes, a person approves, Revit dry-runs first | Accepted (retroactive) |
| [0009](0009-geometric-registration-instead-of-trusting-ai-coordinates.md) | Locate markups by image registration and calibration, not AI-estimated coordinates | Accepted (retroactive) |
| [0010](0010-fixed-script-templates-for-unsupported-edits.md) | Edits the MCP actions can't do use fixed script templates, never AI-written code | Accepted (retroactive) |
| [0011](0011-secrets-and-data-sent-to-external-ai.md) | API keys stay in `.env`; only images go to external AI | Accepted (retroactive) |
| [0012](0012-markup-specs-one-spec-per-change-with-ai-conversation.md) | Markup specs: each markup change is its own spec, talked through with Gemini and applied one to n at a time | Proposed |
| [0013](0013-claude-code-carries-out-manual-specs-via-mcp.md) | Claude Code carries out the specs the app can't send, through the Revit MCP (dry run, then commit per design-option pass) | Proposed |
| [0014](0014-public-repository-and-static-demo.md) | Publish the tools and a sample-data demo; keep project records private | Proposed |
