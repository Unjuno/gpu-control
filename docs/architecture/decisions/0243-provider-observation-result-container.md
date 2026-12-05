# ADR 0243: Require object-shaped provider observation results

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Modal adapter and Sites Worker provider-observation boundary

## Context

Provider observations may include a structured `result` or no result. The Modal
adapter previously normalized any non-object value to `null`, while the Sites
Worker persistence boundary could accept scalar or array values. This made the
same malformed response mean different things across runtimes and could hide a
provider contract violation as a missing result.

## Decision

Accept `result` only when it is an object or `null`/omitted. Reject scalar and
array values: the Modal adapter returns the generated
`provider_observation_result_invalid` error, and the Sites Worker fails the
delegation response closed before persistence. Shared observation vectors
exercise both invalid shapes in both runtimes. Keep nested result validation,
provider-specific evidence, and serialized-size limits in their existing
owners.

## Consequences

Both runtimes now agree on the provider observation container shape, and
malformed data cannot be silently converted to an absent result or persisted.
No valid result format, lifecycle state, database schema, provider behavior, or
public MCP contract changes.

## Verification

The shared Modal and Worker observation tests pass, the generated HTTP error
contract is fresh, and the complete Sites suite plus Gateway provider-runtime
contract suite pass. No live provider was called.
