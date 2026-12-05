# ADR 0308: guard the owner-training cleanup field boundary

## Status

Accepted

## Context

ADR 0170 made `cleanup_state` the canonical owner-training field and retained
`cleanup` only to read durable observations written by older deployments.
Without a source-level invariant, a later adapter or persistence edit could
reintroduce the legacy spelling into a write path. The separate provider
resource `cleanup()` method has a different meaning and must not be merged
with the lifecycle status field.

## Decision

Add a root architecture test that scans Worker and Modal production modules
for legacy field access. Only the Worker training normalizer and Modal
custom-training lifecycle normalizer may read that field; the distinct Modal
provider resource cleanup method is explicitly accounted for. The same test
asserts that new Modal training results and the D1 persisted-field allowlist
use only `cleanup_state`.

## Consequences

- Reintroducing legacy status writes or an unreviewed reader fails the root
  Python suite with a local, actionable failure.
- Provider resource cleanup remains a separate operation and is not affected
  by the field-name guard.
