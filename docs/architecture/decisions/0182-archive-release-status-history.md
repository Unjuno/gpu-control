# ADR 0182: Keep Project Status concise and archive snapshots

**Status:** accepted
**Date:** 2026-12-01

## Context

`docs/STATUS.md` had grown to nearly 2,000 lines. It mixed the current release
boundary with repeated implementation batches and older hosted-state snapshots.
The repetition obscured which claims were current and made routine refreshes
expensive. The architecture progress log already preserves append-only batch
evidence, while dated acceptance records preserve detailed product evidence.

## Decision

- `docs/STATUS.md` is a compact source/release snapshot and navigation entry.
- GitHub PR pages own mutable PR head, review, and check state. Hosted platform
  pages own mutable deployment and provider-account state.
- Historical status text is preserved verbatim in a dated archive when it is
  removed from the entry page; it is not treated as current evidence.
- New implementation batches belong in the append-only architecture progress
  log. The status page links to durable evidence instead of repeating it.
- Refresh the snapshot date and source identities when the entry page changes.

## Consequences

Readers can distinguish source state, hosted state, and historical acceptance
without scanning repeated batch reports. Existing release evidence remains
available in the archive. The archive is not an authority for current state.
