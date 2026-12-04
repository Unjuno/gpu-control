# ADR 0204: Give Gateway artifact IDs one lexical owner

Status: accepted

## Context

The private artifact store and the persisted artifact metadata contract both
validated the same bounded artifact identifier syntax. Keeping separate
regular expressions risked accepting an ID at one boundary and rejecting it
at another.

## Decision

`gpu_gateway.artifact_identity` owns the artifact ID grammar and exact runtime
predicate. Artifact storage and backup verification use the predicate;
persisted metadata and MCP input contracts use the owner's anchored field
pattern. Run IDs, repository IDs, media types, and other identifier domains
remain separately owned.

## Consequences

- Storage, backup verification, persisted metadata, and MCP input validation
  use one artifact ID grammar.
- Existing valid IDs and length limits remain unchanged.
- Focused contract tests cover valid and invalid boundaries and assert source
  ownership.
- No stored artifact layout, persisted representation, migration, or external
  provider behavior changed.
