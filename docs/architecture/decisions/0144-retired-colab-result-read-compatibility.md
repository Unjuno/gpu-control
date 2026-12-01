# ADR 0144: Decode the retired Colab result envelope for historical reads

**Status:** Accepted for the source candidate; A267 extends the shared decoder to listing.

## Context

The retired Colab lifecycle wrote result attributes (`metrics`, `artifacts`,
`source_sha`, and cleanup evidence) directly into the version-2 response's
`machine_state`. The current historical reader expected a nested `result`
object. As a result, an owner could read the stored status but not a completed
legacy result after Colab was removed from the active provider path.

## Decision

Decode the former flattened envelope only when its stored response is version
2 and its run ID, provider, workload, terminal state, and cleanup state match
the owner-bound D1 plan. One decoder projects a fixed allowlist of fields owned
by the old Colab lifecycle for both result retrieval and the owner-facing run
list. The list advertises results only when cleanup is confirmed. Keep the
existing confirmed-cleanup requirement for result reads. Do not contact Google,
restore prepare/submit/cancel, change migrations, or relax artifact ownership
and checksum checks.

## Consequences

Historical result reads work for valid old records while malformed, mismatched,
nonterminal, or uncleaned records remain unavailable. The list and result
operation agree about whether the historical result is available. Only the
result fields in the allowlist are returned, so arbitrary or future persisted
properties do not become part of the public response. Integration fixtures
capture the old envelope and verify the local, owner-bound, provider-free read
path and cleanup gate.
