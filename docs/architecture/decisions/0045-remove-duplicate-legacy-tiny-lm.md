# ADR 0045: Remove the unreferenced legacy Tiny-LM copy

**Status:** Accepted
**Date:** 2026-11-30

## Context

The repository had two Tiny-LM workload trees:

- `workloads/tiny-lm/`, the current canonical source;
- `gateway/workloads/tiny-lm/`, a three-file older copy with slightly stale
  wording.

Repository-wide source and workflow references showed that only the archived
workflow record under `docs/archive/` and historical acceptance notes named
the legacy directory. No current Gateway, Sites, package, active CI, or image
publish path built from it.

## Decision

Delete the unreferenced legacy Python source and Dockerfiles. Preserve the
canonical root workload and historical archive records. Do not create a
compatibility re-export or symlink because no active caller or external path
contract was found.

## Consequences

- There is one maintained Tiny-LM workload source tree.
- Archived workflow records remain historical evidence and are not runnable
  from their former path.
- Any future workload integration must refer to the canonical root path and
  declare its active contract explicitly.
