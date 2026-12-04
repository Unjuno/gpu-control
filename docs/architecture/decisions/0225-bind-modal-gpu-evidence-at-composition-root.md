# ADR 0225: Bind Modal GPU evidence at the composition root

- **Status:** Accepted
- **Date:** 2026-12-03
- **Context:** `readModalGpuProviderEvidence` was re-exported through the
  experiment dispatcher and MCP dispatcher so the Worker entrypoint and an
  integration test could use it. The helper is owned by `modal_gpu_policy.js`;
  the dispatchers do not transform it or provide a useful compatibility
  contract.

## Decision

- Keep `modal_gpu_policy.js` as the sole owner of
  `readModalGpuProviderEvidence`.
- Bind that capability directly in `index.js` and inject it through the
  experiment service contract using the owner-identifying name
  `readModalGpuProviderEvidence`.
- Remove forwarding exports from both dispatchers and the Worker entrypoint.
- Import the helper directly in its focused integration test and guard these
  boundaries in `check-worker-architecture.mjs`.

## Consequences

- Source imports identify the policy owner; dispatchers only route injected
  services.
- No MCP wire behavior, provider policy, account setting, or execution flow
  changes.
- No external permission, migration, deployment, budget, or provider state
  changes.
