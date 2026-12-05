# ADR 0419: validate the provider adapter capabilities projection

**Status:** Accepted
**Date:** 2026-12-06

## Context

The Sites Worker consumes the Modal provider adapter's read-only
`experiment_capabilities` response to decide whether registered adapter-backed
routes are configured. The outer MCP envelope was validated, and owner-training
readiness now has a strict contract (ADR 0418), but provider and workload arrays
were still accepted as loosely shaped lists. Unknown fields, reordered or
missing registered workloads, and inconsistent provider metadata could pass
through the authenticated boundary.

The provider catalog and workload registry already own route IDs, supported
workloads, and paid-fallback policy. The adapter capability projection should
derive from those sources instead of introducing parallel identifier lists.

## Decision

`contracts/provider-adapter-capabilities.json` owns the versioned machine-state
and provider-entry field sets. Sites generates bindings, then validates the
exact machine-state keys, exact provider-entry keys, catalog-derived provider
and workload membership/order, provider fallback values, and the nested
owner-training readiness projection before using any of the response.

The Modal producer derives the same arrays from the generated catalog and
workload registry and checks its emitted shape against the generated field
sets. Provider IDs and workload IDs remain owned by their existing registries;
the contract does not duplicate them.

## Consequences

- Unknown fields or mismatched catalog projections make adapter capabilities
  unavailable at Sites and do not expose partial provider data.
- Adding a route or workload continues to require updating the existing
  registries; the capability consumer automatically follows those authorities.
- This validates the Modal adapter projection only. The Gateway's
  owner-scoped local readiness model and public MCP envelope retain distinct
  responsibilities and are not forced into this schema.
