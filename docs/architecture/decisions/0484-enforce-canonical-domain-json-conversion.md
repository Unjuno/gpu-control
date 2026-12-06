# ADR 0484: Enforce canonical domain JSON conversion

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** Python core domain value serialization.

## Context

A718 moved recursive Enum, Decimal, tuple, list, and dict normalization to
`canonical_json.json_compatible_value`. Two current domain serializers,
`WorkloadRequirements.to_dict()` and `CapabilityEvidence.to_dict()`, must keep
using that owner; the removed `workloads._json_value` helper must not return.

## Decision

Add an AST ownership contract that checks for the unique helper definition,
the import and call from each current domain serializer, and absence of the
retired helper name anywhere in `src/gpu_control`.

## Consequences

- The shared conversion rule is enforced in CI at its owner and use sites.
- New domain serializers must be deliberately added to the consumer inventory.
- Runtime behavior and import graph are unchanged.
