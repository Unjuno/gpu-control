# ADR 0099: give normalized RunPod inventory probes one owner

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

REST v1 and v2 adapters each implemented occupancy and reconciliation probes.
Both clients already return the same complete normalized `{"pods": [...]}`
inventory contract, so the duplicate probe classes repeated validation,
clocking, TTL handling, and evidence construction.

## Decision

`runpod_inventory_probe.py` owns the normalized inventory client protocol and
the two probe implementations. REST v1 and v2 adapter modules re-export their
existing probe names as identity-preserving aliases. A missing or malformed
`pods` list is rejected with the same bounded `RunPodError` before either
occupancy or reconciliation evidence is built.

## Consequences

- Version-specific clients keep ownership of pagination and wire normalization.
- Shared probes consume only the complete normalized inventory contract.
- Existing versioned import names remain available without duplicate probe
  implementations.
- Tests guard identity, missing-list rejection, and the acyclic package graph.
