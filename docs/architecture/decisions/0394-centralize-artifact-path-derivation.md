# ADR 0394: Centralize artifact filesystem path derivation

## Status

Accepted

## Context

The artifact store and Gateway backup tools independently derived the hashed
run-scope directory and content-addressed blob filename. Those derivations
form one persisted filesystem layout and must remain compatible across normal
reads, pruning, backup creation, and restore verification.

## Decision

`gpu_gateway.artifact_identity` owns `artifact_scope_name(owner, run_id)` and
`artifact_blob_name(artifact_id)`. Runtime storage and backup tooling use those
functions. Test fixtures use the same functions; golden values independently
pin the existing layout.

## Consequences

- Runtime storage and backup tooling share one path derivation contract.
- Existing artifact directory and filename values remain unchanged.
- No database migration or artifact rewrite is required.
