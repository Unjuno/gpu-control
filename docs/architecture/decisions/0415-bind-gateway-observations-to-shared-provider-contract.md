# ADR 0415: Bind Gateway observations to the shared provider contract

Sites Worker and the Modal provider adapter consume the shared provider
observation case fixture. The retained Python Gateway had its own tests for
state and structural types, but did not run that fixture. Its normalization
boundary also had no expected run identity, so an observation could carry a
nested `result.run_id` for a different run. Provider `cleanup_state` claims
were not checked there either.

Keep Gateway's richer inline artifact and candidate-receipt fields in its
Gateway-owned `Observation` type. Validate a provider `cleanup_state` claim
against the shared provider claim vocabulary, and require
`normalize_observation` to receive the active Gateway run ID so any nested
result identity must match. `worker_recovery` supplies the persisted job ID.
The same `provider-observation-cases.json` fixture now tests Gateway's
normalization alongside Sites and Modal. Gateway-owned run cleanup values
remain a separate lifecycle and retain `complete`, rather than adopting the
provider claim `confirmed`.

Malformed observations are never persisted as provider results. If the raw
observation still carries a recognized canonical terminal state, recovery may
attempt cleanup using the already-bound persisted provider handle, but it
discards the malformed result and records a Gateway failure. The worker slot
remains reserved until cleanup is independently confirmed; an invalid or
unknown state cannot authorize cleanup. This keeps untrusted result data from
being accepted without allowing a malformed terminal payload to strand a
billable resource. No provider-specific artifact or receipt semantics are
merged into the shared observation contract.
