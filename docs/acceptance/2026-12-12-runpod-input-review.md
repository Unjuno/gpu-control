# RunPod owner-input review — 2026-12-12

The owner-selected RunPod path remains disabled and has not been deployed or
exercised on a real provider. An independent read-only review identified three
issues in the candidate input/worker path: cancellation could be missed after
input retrieval, input transfer and execution each received a full runtime
allowance, and a private staged R2 object could remain after an interrupted
upload. No provider-side security claim follows from the review.

The candidate now checks the exact claimed run before starting and during
execution, treats unavailable control as unknown, and preserves an already
completed result when cancellation races with completion. The shared worker
deadline covers input transfer, source extraction, wheel extraction and the
workload itself. A ready input can be deleted only after the owned run has a
terminal result and separately confirmed cleanup; deletion checks its exact
metadata and verifies absence. Local tests use simulated transports and do not
prove real R2 behavior or provider termination. Polling is not an atomic
guarantee that a workload cannot start between cancellation and its next
control observation, and output-upload time and provider billing are not yet
proven bounded by the plan.

An input left `uploading` remains unresolved: deleting it before proving its
writer stopped could allow a late write after cleanup was reported. The
prototype therefore refuses to claim cleanup for that case. A durable writer
identity, verified writer stop, safe reconciliation, and live verification are
still required before enabling the owner-selected RunPod path.
