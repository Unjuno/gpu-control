# ADR 0299: use the artifact parameter contract in the Hub store

**Status:** Accepted for the source candidate

## Context

After A284, the adapter and ZeroGPU backend used the shared immutable artifact
parameter validator, but `HuggingFaceArtifactStore` still repeated repository
allowlist, revision, path, and checksum syntax checks in its publish/read paths.
That left the canonical validator incomplete across its actual consumers.

## Decision

Use the shared allowlisted-repository predicate before Hub writes and the
shared four-field parameter validator before immutable artifact reads. Keep
Hub-specific path traversal checks, run-to-path binding, content size and
checksum verification, private-repository checks, and provider error behavior
in the artifact store.

## Consequences

All three provider-runtime trust boundaries now use the same artifact
parameter contract. Repository visibility, authorization, run binding, and
downloaded-content verification remain separate responsibilities rather than
being hidden in the lexical validator.
