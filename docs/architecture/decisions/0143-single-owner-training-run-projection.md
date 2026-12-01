# ADR 0143: give persisted training state one projection owner

## Status

Accepted for A262. Offline Sites validation, independent read-only review, and
exact-head CI pass. A263 consolidates the terminal-state set under this same
authority; its offline validation and independent read-only review pass, with
exact-head CI also passing at `c88414bd` (Actions runs `46554705122`,
`46554705196`, `46554704944`). A264 extends the shared owner to persisted
dispatch/cancellation/expiry fallbacks; independent review and exact-head CI
pass at `7eb41b47` (Actions runs `46555641932`, `46555640599`,
`46555640648`).
A265 also preserves that rejection at the `blocking_reason` boundary and in a
user-readable status summary; its independent review and exact-head CI pass at
`411e9acc` (Actions runs `46556754128`, `46556754106`, `46556754150`).

## Context

`training_status` and `training_list` independently parsed the same persisted
provider result and observation columns and derived owner-visible state and
cleanup status. Their rules had already drifted in validation details, creating
a path for an individual run and its list entry to disagree even when both read
the same D1 row.

## Decision

Use one pure `projectTrainingRun` function to validate persisted provider
evidence and derive the shared state, cleanup state, terminal execution state,
and eligible persisted result. Both the exact status read and owner run list
consume this projection. Each caller retains only its own surrounding
responsibilities: status applies prepared/cancelled/blocked/expired fallback
and provider-readiness behavior; the list applies the `dispatching` fallback
for rows with a dispatch claim but no provider observation.

## Consequences

- Both interfaces derive provider state from the same validation and precedence
  rules.
- The projection owns the fallback ordering for persisted cancellation,
  dispatch rejection, dispatch claim, expiry, and prepared state as well as
  provider observations/results.
- Terminal observations remain `cleanup_pending` until cleanup is persisted;
  results are exposed only after confirmed cleanup.
- Persisted dispatch rejections remain visible as a bounded reason in list and
  status responses, with a status summary that explains why execution stopped.
- No D1 schema, external tool schema, provider call, migration, or live run is
  changed by this refactor.
- Tests compare the list and exact status projection through dispatching,
  running, cleanup-pending, cleanup-confirmed failure, and persisted admission
  rejection states.
