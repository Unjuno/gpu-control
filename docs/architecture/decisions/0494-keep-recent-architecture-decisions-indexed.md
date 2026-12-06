# ADR 0494: Keep recent architecture decisions indexed

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** discoverability of current architecture decisions.

## Context

The architecture index's current-reference section stopped at ADR 0482 while
the source and architecture map had advanced through ADR 0493. The latest
Project Checks ownership decisions and graph guard therefore existed but were
not discoverable from the architecture index.

## Decision

Link the twelve newest numbered architecture decision records from the current
architecture index. Add a test that derives this window from the decision
filenames and fails when a new decision is not added to the index.

## Consequences

- Recent design decisions remain reachable from the architecture entrypoint.
- Adding a new numbered decision requires an intentional index update.
- Historical decision records remain available without requiring the index to
duplicate the full archive.
