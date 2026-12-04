# ADR 0049: Share exact-key validation across versioned object contracts

**Status:** Accepted
**Date:** 2026-11-30

## Context

Execution plans, lifecycle receipts and observations, result manifests and
artifacts, and provider result captures each compared payload keys with an
expected set and formatted missing/unknown-key errors. The logic was identical;
only each domain's exception type and label differed.

## Decision

Use `gpu_control.object_contracts.require_exact_keys()` for every exact-key
object check in these domains. Pass the existing domain exception type and
label. Keep schema definitions, JSON decoding limits, field-specific
validation, and serialized contracts in their owning modules.

## Consequences

- Exact-key comparison and error formatting have one implementation.
- Each domain retains its established error class and public message context.
- Architecture tests reject local copies and require each contract module to
  import the canonical helper.
- This does not combine schemas or make the domains depend on each other.
