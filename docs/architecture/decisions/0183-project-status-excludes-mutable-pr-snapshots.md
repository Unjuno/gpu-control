# ADR 0183: Keep mutable pull-request state out of Project Status

- **Status:** accepted
- **Date:** 2026-12-01

## Context

ADR 0181 made GitHub authoritative for pull-request heads, reviews, and checks,
but `docs/STATUS.md` still copied exact head and check results. Subsequent
documentation commits made those statements stale while the page continued to
say GitHub was the live authority.

## Decision

- Keep only the stable product-code revision and source/deployment boundary in
  the Project Status entry page.
- Link to the relevant PR pages for current head/base, open/draft/merge state,
  reviews, and checks. Do not snapshot their hashes, counts, or run identifiers
  in the entry page.
- Keep dated evidence and exact run IDs in append-only progress/history records
  where their observation time and scope are explicit.
- Enforce this boundary with a repository test that permits the product-source
  SHA but rejects other commit/run identifiers in the source-candidate and
  verification sections.

## Consequences

Routine documentation commits no longer require chasing a moving PR head or
repeating check results. Readers can follow the linked PR for mutable state,
while the status page remains useful as a concise source/release boundary.
