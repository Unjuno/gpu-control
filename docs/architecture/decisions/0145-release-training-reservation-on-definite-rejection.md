# ADR 0145: Release a training reservation after definite pre-allocation rejection

## Status

Accepted

## Context

The Sites owner-training submit path reserves the approved Modal cost ceiling
before making its one-time authenticated adapter call. The Modal adapter can
reject a request before recording a dispatch claim when admission is disabled
or the authorization has expired. The run is correctly persisted as blocked,
but leaving its unused reservation in the monthly ledger reduces the available
budget for unrelated future runs.

The same plan may also have a provider observation or result if status polling
won a race with a delayed rejection response. In that case, replacing the
observed run with a rejection or releasing its reservation would corrupt the
run's lifecycle evidence.

## Decision

For the two explicit Modal pre-allocation rejection reasons,
`TRAINING_ADMISSION_DISABLED` and `TRAINING_AUTHORIZATION_EXPIRED`, persist the
rejection and remove the matching unused reservation in one D1 batch. Bind
both writes to owner, run ID, plan fingerprint, source, and exact bounded
reason. Only an unobserved run with no persisted result and no confirmed
cleanup can transition through this operation. If a provider observation or
result already exists, leave the record and reservation untouched and return
the current owner-bound state projection. The shared state projection labels
cleanup `not_required` for these persisted pre-allocation rejections, rather
than `unknown` merely because the dispatch authorization had been consumed.

Keep the dispatch claim and consumed authorization. The rejected exact plan
cannot be resubmitted; a new authorized plan is required. Uncertain adapter
responses and all other failures retain their reservation because a provider
resource may exist.

## Consequences

- Definite no-allocation rejection no longer consumes the shared monthly
  reservation ceiling.
- A crash cannot persist the rejection without releasing its unused
  reservation, or release the reservation without persisting the rejection.
- List and status both report that provider cleanup is not required for a
  confirmed pre-allocation rejection.
- Stale rejection responses cannot overwrite an observed run or free a
  reservation after provider work has become visible.
- This does not change provider execution, account state, deployment, or the
  policy that uncertain dispatch retains budget until reconciled.
