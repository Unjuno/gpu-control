# ADR 0172: Put included-quota zero-cost contracts in the Provider Catalog

**Status:** Accepted; source implemented  
**Date:** 2026-12-01

## Context

ADR 0171 centralized the paid Modal and RunPod budget ceilings, but Kaggle and
Hugging Face ZeroGPU still declared zero-cost and no-paid-fallback behavior in
the D1 check, while `provider-catalog.json` declared only their billing class
and fallback prohibition. A catalog edit could therefore drift from the
owner-visible provider budget projection.

## Decision

For included-quota providers, the catalog's `sites_budget_ceiling` records
zero monthly and per-run monetary ceilings, and the existing
`paid_fallback_allowed: false` remains the fallback authority. The provider
budget projection validates D1 `provider_free_policies` against both catalog
values and derives the public zero-dollar amount from the same contract.
Existing migrations remain unchanged; source tests verify the zero constraints
and seed rows match the catalog.

Included-quota monetary ceilings do not represent provider compute quota,
which remains an external provider state and is never inferred from a zero
price. No paid fallback is introduced when that quota is unavailable.

## Consequences

- All four provider families expose one generated Sites monetary-policy
  contract from the Provider Catalog.
- D1 remains the configured runtime policy authority and fails closed when its
  included-quota rows differ from the catalog.
- Existing Kaggle/ZeroGPU quota, workload, and cleanup semantics remain owned
  by their provider adapters and live capability evidence.
- No migration, provider credential, quota, or hosted setting is changed.
