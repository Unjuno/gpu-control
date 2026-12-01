# ADR 0166: Persist ZeroGPU completion receipts in the existing run ledger

Status: proposed

Context: the approved Hugging Face ZeroGPU Space keeps `/evaluate` and `/status`
receipts in process memory. Sites D1 persists an adapter observation only
after the Modal adapter receives and returns it. If the Space restarts after
computation but before that observation reaches D1, the deterministic request
ID prevents a replacement allocation, but the result is unrecoverable and the
run remains `PROVIDER_STATE_UNAVAILABLE`. Hugging Face documents the default
Space filesystem as ephemeral and recommends attached Buckets for data that
must persist across restarts ([Spaces storage](https://huggingface.co/docs/hub/main/en/spaces-storage)).
Adding such a storage resource would create a new account-level storage and
cost surface.

Proposal: keep Sites D1 as the single owner-visible authority and let the
allowlisted Space post a bounded completion receipt to a dedicated Sites
callback route. Sites would mint a random, run-scoped capability at submit
time, store only its digest with the exact owner/run/fingerprint/request
identity, and pass the capability to the pinned Space through the authenticated
adapter. The callback would validate the capability, plan identity, Space
revision, deterministic request ID, and a shared versioned provider-result
schema, then persist the observation through a compare-and-set update to the
existing `gateway_delegated_plans` record. Duplicate identical receipts would
be idempotent; conflicting or stale receipts would be rejected. The capability
would never be returned to MCP clients or workload output.

The callback may record provider execution completion, but it cannot claim
provider cleanup by itself. Result visibility and cleanup confirmation remain
separate. If the callback cannot be durably accepted, the run stays unresolved
and the system must not submit a replacement. Normal status reconciliation
continues using the same run identity.

Consequences and gates: this reuses the existing Sites/D1 control plane and
adds no provider or storage vendor, but it adds a public HTTPS ingress, an
additive D1 migration, a short-lived bearer capability, callback retry logic,
and a synchronized adapter/Space contract deployment. Before implementation,
review the callback threat model and exact capability lifetime, schema owner,
and Worker invocation cost. Tests must cover forged/expired/cross-run tokens,
replay, conflicting callbacks, concurrent status writes, response loss, Space
restart, result bounds, owner isolation, and cleanup not inferred from a
receipt. Deployment must update the pinned private Space and adapter together.
No endpoint, credential, bucket, account setting, or migration is changed by
this proposal.
