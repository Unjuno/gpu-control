# ADR 0171: Give paid Sites budget ceilings one provider-catalog owner

**Status:** Accepted; source implemented  
**Date:** 2026-12-01

## Context

The paid Sites budget contract had the same Modal and RunPod limits interpreted
in several places: the provider budget reader hard-coded D1 validation values,
the owner-training policy repeated Modal maxima, and the MCP descriptions
repeated dollar amounts. Applied migrations also seed and constrain those
values. A changed policy could therefore make a provider appear unavailable,
let a planning validator accept a different ceiling, or leave agent-visible
cost guidance stale.

## Decision

The paid-provider `sites_budget_ceiling` in
`sites/gpu-control-sites/workloads/provider-catalog.json` owns the maximum
Sites-side monthly and per-run budget values. Generated Worker and Modal
catalogs carry those values. The D1 policy remains the runtime authority for
the active configured limits and reservations, but `provider_budget_policy.js`
fails closed unless its paid rows match the catalog ceiling. Owner-training
validation and MCP cost descriptions derive their upper bounds and displayed
amounts from the same catalog values.

Already-applied migrations remain append-only and unchanged. A regression
compares their Modal and RunPod constraints/seeds to the catalog, so changing
one side without a forward migration and deliberate contract update fails
verification. Included-quota providers retain their separate zero-cost and no
paid-fallback policy.

## Consequences

- A paid Sites ceiling change has one provider-catalog source and regenerates
  Worker/Modal consumers; the D1 migration must still be explicitly reviewed.
- A missing or conflicting D1 policy remains unavailable rather than being
  silently replaced by the catalog value.
- MAP's narrower per-run and monthly lane limits remain distinct from the
  shared Modal provider ceiling.
- Modal account usage evidence is a separate external-account fact; matching
  values do not make it the same policy as the Sites reservation ledger.
- Source checks do not verify current provider billing settings or account
  charges.
