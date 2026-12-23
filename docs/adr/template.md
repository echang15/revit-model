# ADR-NNNN: <short decision, stated as a choice, e.g. "Use X for Y">

- **Status:** Proposed | Accepted | Rejected | Deprecated | Superseded by ADR-NNNN
- **Date:** YYYY-MM-DD
- **Deciders:** <roles, not names, e.g. project lead, BIM manager>
- **Supersedes:** <ADR-NNNN, or leave out>

## Intent

What the person asked for and why, quoted in their own words where possible (from chat, a redline or an email). Add what outcome they want: what "done" looks like to them. Note any clarifications or choices they made along the way, with dates.

> "<the request, verbatim>" (project lead, YYYY-MM-DD)

## Context

What problem or constraint forces a decision now? State the facts, including the limits of the tools involved. Someone with no memory of the project should understand why this mattered.

## Options considered

1. **Option A:** one line. Pros / cons.
2. **Option B:** one line. Pros / cons.

## Decision

What we chose, in one or two plain sentences, followed by the rules it implies.

## Consequences

- **Good:** what gets easier or safer.
- **Bad / costs:** what gets harder, what we give up, what to watch for.
- **Follow-ups:** work this decision creates, if any.

## Implementation: MCP scripts

Every Revit MCP call that carried out this decision, in the order run: probes, dry runs and commits, including failed or abandoned runs. Leave this section out only if nothing was run against the model.

| # | Tool | Mode | Purpose line | Job ID | Result |
|---|---|---|---|---|---|
| 1 | `revit_execute_code` | dry run | `// Purpose: …` | `…` | rolled back; would change N elements |
| 2 | `revit_execute_code` | commit | `// Purpose: …` | `…` | committed; undo entry "MCP (claude-code): Execute code"; N added / M modified / K deleted |

The code is **exactly as sent**, not tidied up afterwards:

- **Short scripts (up to ~60 lines):** inline, as below.
- **Longer scripts, or `revit_run_actions` step lists:** a file in `docs/adr/NNNN/`, named `NN-<dry-run|commit>-<short-name>.cs` or `.json`, linked from the table.

<details><summary>Run 2: commit</summary>

```csharp
// Purpose: … (commit)
public static class Script { public static object Execute(ScriptContext ctx) { … } }
```

</details>

## Links

Code, documents or earlier ADRs this relates to.
