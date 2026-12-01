# ADR 0173: Route custom repositories through the training tools

**Status:** Accepted; source implemented  
**Date:** 2026-12-01

## Context

The MCP `experiment_prepare` schema retains repository and commit fields for
its fixed registered-workload contract. The tool description identified its
registered workloads, but did not explicitly say that those fields do not
admit arbitrary repository code. The separate GitHub training flow registers
an owner-selected repository, pins and validates its manifest and locked
dependencies, then prepares an exact bounded plan.

## Decision

The `experiment_prepare` description explicitly limits that tool to fixed
registered workloads and routes user-selected GitHub models/repositories to
`training_register` followed by `training_prepare`. It tells the agent to
retain the returned registration ID internally. An MCP contract test locks
this routing guidance.

## Consequences

- ChatGPT agents have an explicit path for fixed workloads versus custom
  repository training.
- The user does not need to supply or remember the internal registration ID.
- Tool schemas, execution behavior, authorization, and admission are unchanged.
- This improves agent guidance only; it does not prove a live ChatGPT client
  has the deployed tools or that a provider is currently available.
