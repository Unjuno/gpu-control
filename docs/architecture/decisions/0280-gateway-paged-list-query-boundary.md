# ADR 0280: Keep canonical experiment listing off the legacy list read path

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

The ChatGPT-facing `experiment_list` tool already ran an owner-scoped query
with filters, cursor pagination, and a bounded page size. It then called
`ExperimentService.list()` solely to read `worker_last_seen_at`. That legacy
list method fetched and projected up to 50 additional runs, repeating database
work and result validation unrelated to the requested page.

## Decision

The canonical paged list query reads the worker heartbeat from the control row
using its existing database connection. Its run filters, cursor encoding,
response envelope, and worker timestamp field remain unchanged. The separate
`ExperimentService.list()` behavior remains available to its existing caller.

## Consequences

- A canonical list request no longer fetches and revalidates a second page of
  unrelated run rows.
- The page and worker heartbeat use one connection/read scope.
- A runtime test fails if canonical listing calls the legacy list method.
- No pagination, authorization, or public response contract changes.
