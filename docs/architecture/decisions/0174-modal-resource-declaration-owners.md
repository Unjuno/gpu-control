# ADR 0174: Inventory Modal resource declaration owners

**Status:** Accepted; source implemented  
**Date:** 2026-12-01

## Context

The runtime environment scanner covers statically named Modal settings, but
the source inventory did not identify owners for Modal App, persistent Volume,
Dict, and Secret declarations. The deployment source contains multiple
intentional boundaries: MAP identities are generated cross-runtime, the
Provider Adapter owns its shared journals and staging Volumes, and the GPU
canary is deliberately isolated from control-plane modules (ADR 0063).

## Decision

Record the source declaration and consumption boundaries in
`configuration-ownership.md`. Extend the existing configuration-ownership
contract test to scan Modal runtime ASTs and restrict `modal.App`, persistent
`Volume.from_name` calls that specify `create_if_missing`, `Dict.from_name`,
and `Secret.from_name` declarations to their current owner modules. Calls that
only retrieve an existing resource without a creation policy remain consumers.
Keep the canary's separate app literal; the existing route test verifies that
it matches the workload registry identity.

## Consequences

- New resource declaration sites require an explicit ownership change.
- Existing creation and lookup semantics remain unchanged.
- Secret names are inventoried as resource references; secret values and hosted
  account state are not inspected.
- This source contract does not prove that hosted Modal resources exist or are
  attached to a deployment.
