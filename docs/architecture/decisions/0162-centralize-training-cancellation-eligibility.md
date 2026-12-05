# ADR 0162: Centralize owner-training cancellation eligibility

Status: accepted

Context: owner-training status projection and delegated status handling kept
separate lists of states that offered `training_cancel`. The status projection
also failed to offer another `training_status` action after `cancel_requested`,
leaving an in-progress cancellation without a visible polling path.

Decision: define the cancellable provider observation states once in the
canonical lifecycle JSON and generate Worker and Modal bindings. Require the
cancellable set to be a subset of the observation set. Derive provider-pollable
states from the ordered reconciliation states minus terminal states. A
`cancel_requested` run remains pollable but cannot be cancelled again.

Consequences: list/status projection and delegated lifecycle responses agree
on which operations remain available. No persisted state, schema, provider
resource, account, budget, or deployment is changed.
