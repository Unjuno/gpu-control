# ADR 0170: Make the fixed RunPod endpoint provider-catalog-owned

**Status:** Accepted; source implemented  
**Date:** 2026-12-01

## Context

The Modal relay used a fixed RunPod endpoint ID in source, while Sites read a
separate `RUNPOD_SERVERLESS_ENDPOINT_ID` binding and used it to validate the
provider's endpoint response. A mismatch did not fail configuration until the
provider evidence call, and operators had to keep two runtime values aligned.
The provider catalog already generates route metadata for both Worker and
Modal, so the endpoint is part of the existing route identity contract.

## Decision

The `runpod_gpu.endpoint_id` field in
`sites/gpu-control-sites/workloads/provider-catalog.json` is the single runtime
source of the fixed endpoint ID. The generated Worker catalog supplies the
plan/client identity; the generated Modal catalog supplies the relay path.
Remove the redundant Sites binding. Keep `policies/repository-state.yaml` as a
separate approval and deployed-resource record, and test that both exception
records continue to match the runtime catalog.

## Consequences

- Changing the fixed endpoint now changes one runtime catalog and regenerates
  both consumers together.
- A stale generated registry or a drifted repository-state exception fails
  verification.
- The generated source contract does not verify that the remote endpoint still
  exists or retains its reviewed hardware, image, worker, timeout, and network
  configuration; provider health evidence remains responsible for that.
- No endpoint allocation, credential access, configuration mutation, or GPU
  execution is part of this decision.
