# ADR 0101: give mapping-shape validation one owner

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

RunPod REST v1/v2 adapters, the inventory probe, and reconciliation each
implemented the same mapping check and constructed the same JSON-object error.
Their callers differ in labels and lifecycle role, but the structural rule is
shared.

## Decision

`object_contracts.require_mapping` owns the mapping-shape check. REST v1/v2,
inventory, and reconciliation boundaries pass `RunPodError`, preserving the
provider boundary's public exception type and existing label-based message.
Version-specific Pod normalization and wire-field validation stay in their
respective adapters. A package-boundary test prevents local mapping
validators from returning.

## Consequences

- One implementation defines this shared object-shape rule.
- Error ownership remains in `runpod_errors.py`; callers supply the error type.
- REST v1/v2 keep distinct schemas; inventory and reconciliation keep their
  distinct lifecycle responsibilities.
- Existing call signatures and provider response semantics remain intact.
