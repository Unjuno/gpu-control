# ADR 0106: separate Sites delegated operation routing and Modal lease writes

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The Sites Worker module `delegated_experiment_lifecycle.js` handled plan
preparation and submission alongside status, cancellation, and artifact
retrieval. Its operation routing also wrote the Modal GPU active-lease journal,
while submission owned other transitions in the same table. This blurred
command lifecycle boundaries and allowed multiple modules to mutate one
provider state journal.

## Decision

Keep delegated preparation and submission in
`delegated_experiment_lifecycle.js`; move status, cancellation, and artifact
routing to `delegated_experiment_operations.js`. Make
`modal_gpu_active_lease.js` the sole mutation owner for reservation,
activation, cancel-pending, and release transitions. Both lifecycle paths call
these named operations. Extend the static architecture guard so any direct
mutation outside the owner fails.

## Consequences

- The MCP dispatcher routes lifecycle writes and run operations through
  distinct focused modules.
- Modal GPU lease transitions have one auditable persistence boundary.
- Existing tool names, owner binding, state transitions, and response
  contracts remain unchanged.
- Tests and exact-head CI protect the routing and journal ownership boundary.
- This is a source refactor only; it does not deploy Sites or invoke a
  provider.

The original combined plan module was later split into
`delegated_experiment_prepare.js` and `delegated_experiment_submission.js`
under ADR 0404. This record preserves the earlier boundary decision at PR #72.
