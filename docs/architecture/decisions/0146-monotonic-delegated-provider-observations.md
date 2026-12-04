# ADR 0146: Keep delegated provider observations monotonic

## Status

Accepted

## Context

Delegated Modal, Kaggle, and Hugging Face calls can overlap when a chat retries,
polls, or reconnects while an earlier provider request is still in flight.
Writing each response directly to the D1 plan lets a slow `queued` or `running`
response replace a newer terminal state, cleanup confirmation, or result.
The caller also returned that stale response immediately, so the owner-visible
answer could disagree with the durable row.

## Decision

Persist observations with a bounded compare-and-set loop over the owner-bound
run's current provider state and response. Choose the stronger lifecycle
observation, reject conflicting terminal transitions, and never downgrade
cleanup evidence. Allow the same terminal state to advance when cleanup
evidence strengthens. Preserve an existing result when a later status response
omits it, and merge newly returned result fields without replacing already
persisted values. A more specific provider handle may replace the deterministic
`modal_spawn_v1` handle while keeping the selected state. Return the persisted
observation from submit/status/result/cancel operations after the save; if the
row cannot be read or a bounded CAS cannot produce a stable latest snapshot,
fail closed instead of returning the stale provider payload.

No provider request, background reconciler, new schema, or alternative source
of lifecycle authority is introduced. Sites D1 remains the owner-visible
projection and provider observations remain external evidence.

## Consequences

- Concurrent delegated provider polls cannot move saved execution or cleanup
  state backward.
- The response returned to ChatGPT follows the same persisted authority as
  subsequent list and status reads.
- Provider handle detail and result fields remain available when a later
  response is less complete.
- This does not resolve historical live provider errors or prove deployment.
