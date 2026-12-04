# ADR 0149: Name and isolate historical Colab artifact reads

- **Status:** accepted and implemented in the PR #81 source candidate.
- **Date:** 2026-12-01
- **Scope:** Sites Worker R2 access for active run results and retired Colab artifacts.

## Context

After Colab execution was retired, `worker/run_artifacts.js` still exported a
generic-looking `readVerifiedRunArtifactObjectChunk` whose only caller served
legacy Colab records. The same module also retained
`putVerifiedRunArtifactObject`, but repository-wide search found no caller.
The dead writer and generic read name obscured which R2 object namespace the
compatibility path could access.

## Decision

1. Keep raw Sites R2 access in `worker/run_artifacts.js`, preserving ADR 0019's
   single storage boundary.
2. Name the legacy reader
   `readVerifiedColabHistoryArtifactChunk` and bind its key validation to the
   historical `colab/runs/.../artifact-NN` namespace.
3. Delete the unreferenced `putVerifiedRunArtifactObject`; historical reads
   remain read-only and active result persistence continues through the
   existing `persistRunResultArtifact`/`readRunResultArtifact` contracts.
4. Keep the caller in `retired_colab_artifacts.js` owner-scoped and preserve
   the existing D1 index, key format, metadata binding, size bound, and
   checksum verification.

## Consequences

The current artifact API no longer presents a Colab-only reader as generic,
and dead write behavior is removed. A regression test proves a current
`runs/...` object key is rejected before any R2 read from the retired history
path. Existing historical Colab objects and D1 migrations remain compatible.

## Revisit when

A supported provider introduces another independently versioned object
namespace; add that path through an explicit owner and contract rather than
relaxing the historical Colab key validator.
