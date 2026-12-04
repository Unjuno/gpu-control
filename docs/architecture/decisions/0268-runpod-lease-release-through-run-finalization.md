# ADR 0268: Release RunPod account leases through run finalization

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-03

## Context

`Store.release_provider_account_lease` could mark only the provider lease as
released after cleanup, without finalizing the owner-visible Gateway run or
releasing its active slot. No production caller used it. Worker cleanup uses
`finish_run_after_provider_cleanup`, which validates the exact lease, provider
resource, run intent, cleanup state, and active slot before atomically releasing
the lease and finishing the run. Pre-submission aborts use a distinct atomic
method because no provider resource was created.

## Decision

Remove the unused lease-only release method. The supported release paths are
the existing atomic cleanup finalization and proven pre-submission abort
operations. Keep the standalone lease reservation and transition primitives
used for intermediate states; do not let them release a cleanup-pending lease.

## Consequences

- There is one production cleanup release path and it keeps provider lease,
  owner-visible run, and active-slot state consistent in one transaction.
- Existing lease reuse after confirmed cleanup remains supported and is tested
  through the integrated cleanup lifecycle.
- The Gateway's internal method surface no longer advertises a release path
  that has no production caller and can leave the run record unfinished.

## Verification

Provider lease lifecycle and cleanup tests prove the account remains reserved
while cleanup is pending, becomes reusable after integrated confirmed cleanup,
and terminal pre-submission abort releases only the reserved lease. A contract
test prevents the standalone release method from returning.
