# ADR 0068: Compose provider capability from distinct authorities

- **Status:** accepted for architecture documentation and follow-up contract
  work; no runtime response or policy is changed by this decision record.
- **Date:** 2026-11-30
- **Scope:** Sites provider catalog, capability read model, D1 budget policy,
  admission/configuration inputs, and the Python capability evidence model.

## Context

The architecture backlog described provider capability and cost as if they
should be collapsed into one cross-runtime contract. Current source already has
several deliberately different facts with different lifetimes and owners. A
single stored record would mix stable route metadata with mutable budget
reservations, current readiness and time-bounded market evidence.

## Decision

1. `sites/gpu-control-sites/workloads/provider-catalog.json` owns the Sites
   product's stable provider and route identities, billing classification,
   adapter-host role, and declared route shape. The workload-registry generator
   validates provider references and workload-to-route compatibility, then
   emits `worker/provider_catalog.js` as a derived artifact.
2. Sites D1 owns mutable budget policies and reservations. The Modal shared
   compute ledger is governed by ADR 0005; other provider budgets retain their
   independent policy scopes. `worker/provider_budget_policy.js` reads and
   projects those ledgers; the static catalog does not override them.
3. `worker/provider_capabilities.js` is the agent-facing read model. It
   combines catalog metadata with current configuration, route-specific
   admission, provider-specific checks and budget projections. A configured
   adapter host alone never proves that a compute route is configured, enabled,
   admitted or runnable.
4. `src/gpu_control/capabilities.py` remains a separate Python control-library
   schema for time-bounded availability, hardware, prices and quota evidence.
   Its evidence semantics are not interchangeable with the Sites execution
   read model. Do not unify the schemas or add synchronization until an actual
   consumer requires the same fact with a shared provenance and lifecycle.
5. A missing, stale or contradictory dynamic input fails closed in the owning
   runtime. One capability response is a read model over these authorities,
   not a new owner for them and not an account-level billing stop.

## Consequences

- Provider identity, route identity, adapter hosting, current readiness and
  spend policy stay separately reviewable while an agent receives one coherent
  capability projection.
- Cross-runtime consistency means matching shared semantics where a real
  consumer exists, not forcing unlike evidence models into one schema.
- Existing generator, budget-policy and capabilities integration tests enforce
  the core projection boundaries. Future route additions must extend those
  contracts; they must not infer readiness from static metadata.

## Evidence and limits

- Static catalog and generator: `workloads/provider-catalog.json` and
  `scripts/generate_workload_registry.mjs`.
- Sites projection and budget authority: `worker/provider_capabilities.js`,
  `worker/provider_budget_policy.js`, and ADR 0005.
- Separate Python evidence schema: `src/gpu_control/capabilities.py`.
- This ADR records source ownership only. It does not claim that production D1
  rows, provider accounts, deployed configuration, or live readiness were
  checked or changed.
