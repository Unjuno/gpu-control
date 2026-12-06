# ADR 0491: Isolate Project Checks public publication

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** public GitHub comment publication from the separate reporter job.

## Context

The reporter runner read the untrusted execution artifact, reconstructed its
strict public receipt, escaped Markdown control characters, bounded the output,
formed the Actions link, retrieved the scoped comment token, and posted it.
This was a publication boundary, separate from receipt validation and workflow
orchestration.

## Decision

Move receipt loading, strict sanitization, Markdown-safe rendering, output
bounds, and comment creation to `project_control.publisher`. Keep token
retrieval in the runner and pass it to the publisher; inject the posting
function in tests. The publisher uses the existing receipt sanitizer and
fixed-origin API owner. Add tests for normal publication, missing runner
reports, and missing tokens. Do not retain runner aliases.

## Consequences

- The reporter's public side effect and disclosure policy have one owner.
- Token access remains limited to the reporting workflow and is not forwarded
  to workload code.
- Artifact content remains untrusted; only the reconstructed receipt is
  rendered and posted.
- Existing report schema, escaping, size limits, and stable error codes remain.
