# ADR 0163: Preserve uncertain ZeroGPU receipt state

Status: accepted

Context: the approved private Hugging Face ZeroGPU Space keeps request results
in process memory. After a Space restart, its status endpoint returned
`failed` for an absent request, which could convert missing evidence into a
terminal failure and let normal cleanup handling treat that response as
confirmed. Its cancel endpoint also wrote `cancelled` for an absent request,
although it cannot interrupt an accepted evaluation.

Decision: return `unknown` when the Space has no receipt. The Modal adapter
maps that response to the bounded `PROVIDER_STATE_UNAVAILABLE` error and does
not persist a terminal observation, release lifecycle state, or create a
replacement job. Treat ZeroGPU cancellation as unsupported in both the
registered workload and adapter; its compatibility endpoint reports
`unsupported` and makes no state change.

Consequences: known evaluation results remain queryable while the Space
process retains them. After process restart, the exact run may remain unresolved
because no durable external receipt exists; status can be retried, but the
system does not claim failure, cancellation, or cleanup without evidence.
Durable recovery requires a separate reviewed persistence design. Before this
adapter change can be deployed, the allowlisted private Space must also be
updated to the `unknown`/`unsupported` behavior and its new immutable revision
and contract digest recorded; deploying only one side would leave the old
false-terminal behavior in production. No Space, provider account, credential,
artifact, budget, or deployment is changed by this source decision.
