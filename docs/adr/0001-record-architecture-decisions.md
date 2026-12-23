# ADR-0001: Record architecture decisions

- **Status:** Accepted
- **Date:** 2026-12-15
- **Deciders:** project lead

## Context

This project mixes a Revit model, Python tools, a web app, AI services and an AI coding assistant that edits the model through the Revit MCP. Many choices only make sense with their backstory. Examples: why model groups are moved by a script template, why the walkthrough uses a duplicated camera, and why AI images appear only on still frames. That backstory currently lives in chat transcripts and one person's memory, and the project is about to be reported to the principal architects.

## Options considered

1. **Keep decisions in chat history and READMEs.** No effort, but hard to find and easy to lose. READMEs describe *what*, not *why*.
2. **A wiki or shared document.** Visible to more people, but drifts away from the code it describes.
3. **ADRs in the repository** (`docs/adr/`): short, numbered, immutable Markdown files kept next to the code.

## Decision

We keep Architecture Decision Records in `docs/adr/`, following the process in `docs/adr/README.md`. Significant decisions about tools, workflows, external services and how the model is edited get an ADR. Building design decisions stay in the redline record.

## Consequences

- **Good:** new people, and new AI sessions, can learn *why* before changing anything. Reversals are explicit, because a new ADR supersedes the old one.
- **Bad / costs:** a few minutes per decision. ADRs 0002–0011 were written retroactively from session notes, so their "options considered" sections are reconstructions.
- **Follow-ups:** `CLAUDE.md` tells AI assistants to read the ADRs and propose a new one when they make a significant decision.

## Links

`docs/adr/README.md`, `docs/adr/template.md`
