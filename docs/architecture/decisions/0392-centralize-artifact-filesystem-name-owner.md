# ADR 0392: Centralize artifact filesystem name validation

## Status

Accepted

## Context

The Gateway artifact store, backup verifier and offline permissions migration
validated artifact scope-directory names and content-addressed `.blob` file
names with independently compiled rules. Their persisted path format must not
drift between normal operation, recovery and maintenance.

## Decision

`gpu_gateway.artifact_identity` owns `is_artifact_scope_name` and
`is_artifact_blob_name`. Scope names use the shared Python core's lowercase
64-hex syntax; blob names use that same syntax plus the fixed `.blob` suffix.
ArtifactStore and the two deployment scripts call these validators. Artifact
SHA-256 fields use the core's shared 64-hex fragment as well.

## Consequences

- Runtime storage and both offline filesystem utilities accept the same scope
  and blob names as the artifact identity boundary.
- Existing names and stored artifacts remain unchanged; no migration is
  required.
- Tests guard accepted/rejected boundary cases and prevent the two utilities
  from reintroducing local copies.
