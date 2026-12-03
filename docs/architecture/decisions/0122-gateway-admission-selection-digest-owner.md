# ADR 0122: use the core digest for Gateway admission and selection

## Status

Accepted for A242.

## Context

Gateway local CPU admission and GPU candidate plan revalidation each computed
SHA-256 over sorted, compact, finite-number JSON. The Python control package
already owns that representation and digest in
`gpu_control.canonical_json.sha256_digest`, also used by Gateway plan and
service fingerprints. Keeping independent copies risked persisted manifest
and policy identity drifting between prepare, revalidation, and other digest
consumers.

## Decision

Use `sha256_digest` for workload-manifest digests in CPU and GPU flows and for
local CPU policy digests. Preserve the independent JSON serialization of
`plan.parameters` in `matches_registered_local_workload`: that call validates
that persisted parameters are serializable and is not used to produce a
digest. An AST contract requires all five digest-producing functions to call
the core helper and rejects local JSON/hash implementations there.

The shared helper uses the same `ensure_ascii=True`, sorted-key, compact
separators, `allow_nan=False`, UTF-8, lowercase-hex behavior as the replaced
expressions, so persisted digests remain byte-for-byte compatible.

## Consequences

- CPU admission, GPU candidate selection, and the existing plan/service
  fingerprint paths share one digest authority.
- The parameter serializability check and policy parsing remain in the domain
  module because they serve distinct validation and configuration duties.
- No provider behavior, persisted schema, digest value, or runtime setting is
  intended to change.
