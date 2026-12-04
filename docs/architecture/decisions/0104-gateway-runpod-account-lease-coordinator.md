# ADR 0104: give Gateway RunPod account leases one coordinator

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The Gateway Worker prepared RunPod account-wide reservations, while submission
and recovery independently called the Store transition API with the same run,
owner, fingerprint, worker-claim, authorization, and provider identity. Cleanup
also reread and transitioned the lease in the Worker. This spread RunPod
provider state rules across the generic worker and both lifecycle stages.

## Decision

`RunPodAccountLeaseCoordinator` owns RunPod lease preparation and reservation,
claim-bound reads, lease state transitions, provider-resource activation, and
cleanup-context validation. Its transition method supplies the exact durable
identity fields for every Store operation. Submission and recovery delegate
these operations to the coordinator. The Store remains the authority for
durable data and atomic lease/run transactions; Worker remains the authority
for generic run state and terminal-result construction.

## Consequences

- RunPod lease identity projection and ordinary transitions have one
  orchestration owner.
- Worker submission/recovery retain when-to-transition decisions but no longer
  construct provider lease database calls.
- Atomic provider cleanup plus run finalization remains in the Store contract,
  with the Worker composing the terminal run record.
- Package-boundary tests prevent direct lease transitions from returning to
  the Worker or its lifecycle stages.
