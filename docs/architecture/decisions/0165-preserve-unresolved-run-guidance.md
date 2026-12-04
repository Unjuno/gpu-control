# ADR 0165: Preserve unresolved run identity in MCP guidance

Status: accepted

Context: Hugging Face ZeroGPU can lose its in-memory receipt after a Space
restart. The server correctly returns `PROVIDER_STATE_UNAVAILABLE` and keeps
the same run unresolved, but the `experiment_status` tool description did not
tell an agent what to do with that response. An agent could otherwise treat a
transient status failure as a reason to create a replacement experiment.

Decision: tell agents to retain the existing run identity, retry status or use
`experiment_reconcile`, and never submit a replacement run after
`PROVIDER_STATE_UNAVAILABLE`. Add a tool-contract regression for this guidance.

Consequences: ordinary chat recovery has an explicit next step while preserving
the server's existing no-duplicate-run boundary. This does not make a lost
ZeroGPU receipt recoverable; the run may remain unresolved until durable
provider receipts are designed and deployed. No provider call, deployment,
credential, budget, or account setting is changed.
