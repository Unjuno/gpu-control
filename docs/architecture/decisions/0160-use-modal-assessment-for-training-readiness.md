# ADR 0160: Use the Modal budget assessment for training readiness

Status: accepted

Context: owner-selected training readiness exposed a raw policy-envelope flag
(`budgetPolicy.state === "ready"`) separately from the Modal-specific budget
assessment used for its `budget_policy` projection and dispatch gate. A
malformed or incomplete policy could therefore report
`provider_budget_policy_ready=true` while the same lane reported its Modal
policy as unavailable.

Decision: derive owner-training budget-policy readiness from the single
`assessModalTrainingBudget(...).policyAvailable` result. Keep shared provider
policy availability and the lane-specific Modal budget as separate concepts;
do not allow a ready envelope to substitute for a validated Modal budget row.

Consequences: owner-training readiness fields now agree with the exact policy
used by its budget projection and prepare gate. A missing or malformed Modal
row remains unavailable even if a caller supplies a `ready` envelope. No
database, account, or provider configuration is changed.
