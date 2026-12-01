# ADR 0161: Centralize owner-training reconciliation order

Status: accepted

Context: the owner-training status handler had a local rank map to resolve a
concurrent status poll after a compare-and-set persistence failure. The same
training lifecycle already has a generated cross-runtime state contract, but
the conflict path was an untracked second authority. The local sequence also
intentionally cannot rank `uncertain`: uncertainty is not evidence of progress.

Decision: define the comparable local training reconciliation states and their
progress order in `contracts/provider-lifecycle-states.json`, and generate the
Worker and Modal bindings from that source. Require the order to be monotone,
require every terminal training state to share the final rank, and keep
`uncertain` outside the ordered states. The Worker uses this contract when
deciding whether a concurrently persisted state is ahead of a stale response.

Consequences: status conflict resolution has one explicit lifecycle authority
without conflating provider observations, local cleanup-pending projection,
and uncertain outcomes. Existing ordering behavior is preserved; this changes
no database schema, provider operation, account, budget, or deployment.
