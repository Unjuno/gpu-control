# ADR 0184: Centralize authenticated GitHub source reads

- **Status:** accepted
- **Date:** 2026-12-01

## Context

The owner-selected source registration and immutable-manifest workflows read
GitHub through two modules. Both independently constructed authenticated GETs
with the same API-version header, five-second timeout, redirect rejection,
bounded response body, strict UTF-8 decoding, and JSON parsing. Maintaining
those security properties in parallel allowed one path to drift from the
other.

## Decision

- `worker/github_api_read.js` owns the read-only GitHub API transport contract:
  HTTPS API-origin validation, GET-only requests, optional exact-repository
  installation-token attachment, redirect rejection, timeout, bounded bodies,
  strict JSON decoding, and value-free bounded failures.
- Source registration and manifest validation use this reader; callers retain
  their domain-specific 404, invalid-manifest, and lockfile-readiness behavior.
- The reader does not expose token values or accept non-GitHub destinations.
  Mutating GitHub operations are outside this interface.
- Contract tests protect the shared transport and prevent the two consumers
  from reintroducing a parallel request implementation.

## Consequences

One module now owns the common credential and response-handling boundary.
Repository and commit validation remains in the source domain; manifest and
lockfile validation remains in the experiment-contract domain. Future GitHub
read flows can reuse a reviewed bounded transport without merging distinct
business error semantics.
