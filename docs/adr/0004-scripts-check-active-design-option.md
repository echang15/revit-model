# ADR-0004: Scripts check the active design option and stop if it's wrong

- **Status:** Accepted (recorded retroactively)
- **Date:** 2026-12-15
- **Deciders:** project lead

## Context

The Pacific Continental model holds three house variants as design options: El Cabrillo (primary), The Charmant and The Dover. Exterior walls, windows and roofs live in each option. Interior partitions, most rooms, ceilings and furniture live in the Main Model.

New elements always go into the **active** design option. The Revit API can read the active option (`DesignOption.GetActiveDesignOptionId`) but **cannot set it**, and design-option visibility per view isn't exposed to the API either. A script run with the wrong option active silently puts elements in the wrong variant.

## Options considered

1. **Trust the person to set the option.** Simple, but a silent failure.
2. **Work around the API:** for example, create elements and then try to move them between options. That isn't supported, so it would be fragile.
3. **Check, then stop:** each script states which option it needs, checks the active one, and aborts with a clear message if it's wrong.

## Decision

Scripts that create elements declare the design option they need and **abort before changing anything** if it isn't active. Edits that span options are split into separate passes, and the person switches the option between them using the Design Options dropdown in Revit's status bar. Rendering avoids per-view option settings by duplicating a camera that already shows the right option (see ADR-0005).

## Consequences

- **Good:** no elements land in the wrong variant unnoticed.
- **Bad / costs:**
  - More passes, and more manual steps for the person.
  - Main-model rooms take their boundaries from the *primary* option, so some Dover rooms report the wrong area. Closet 01A is an open item.
  - Interior changes in the Main Model affect **all three** variants. Every change summary must say so.

## Links

`DOVER_L1_REDLINES.md` §1, ADR-0005
