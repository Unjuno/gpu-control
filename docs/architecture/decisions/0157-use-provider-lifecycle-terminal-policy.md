# ADR 0157: Use the provider lifecycle contract for terminal cleanup

Status: accepted

Context: the provider terminal observation set was generated centrally for
Worker and Modal, but delegated lifecycle handling, delegated run listing,
RunPod lease recovery, cancellation, SQL lease-release predicates, and
reconciliation selection each repeated the literal
`[succeeded, failed, cancelled]`. These checks govern the same provider
terminal-and-cleanup fact, while training lifecycle states are a separate
concept with their own contract.

Decision: callers use `runCleanupConfirmedAfterTerminal` from
`run_output_policy.js`, which consumes the generated provider lifecycle
contract. SQL predicates use generated placeholder counts and bind the same
contract values. Add a Worker architecture guard against reintroducing a
duplicate provider terminal list in JavaScript arrays or SQL `IN` clauses.
Leave training terminal transitions and active state logic with their existing
owners.

Consequences: provider result visibility and cleanup-dependent lease decisions
share the same terminal vocabulary. Tests cover reordered lists, comments,
trailing commas, and SQL clauses so the source guard matches common valid
syntax. No runtime behavior changes for currently classified provider states,
and no provider state or resource is contacted or mutated.
