# ADR 0107: give Sites experiment routing a feature boundary

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

`mcp_tool_dispatch.js` performed authenticated MCP composition and also owned
provider selection and routing for capabilities, preparation, submission,
status, cancellation, reconciliation, results, artifacts, and run listing.
That coupled transport composition to each experiment lifecycle and provider
implementation.

## Decision

Keep authentication and dispatch among GitHub, Colab, training, and experiment
tool families in `mcp_tool_dispatch.js`. Move experiment tool membership,
provider selection, and lifecycle routing into `experiment_tool_dispatch.js`.
Construct the owner-bound GitHub source token resolver once in the authenticated
dispatcher and pass it into the experiment and training feature handlers.
Protect the boundary with static architecture assertions.

## Consequences

- Provider lifecycle imports are owned by the experiment feature dispatcher.
- The transport module has one experiment-family delegation point.
- Tool names, input validation, provider routing order, and result contracts
  remain unchanged.
- The shared source-token resolver continues to be bound to the authenticated
  owner and selected repository.
- This source refactor does not deploy Sites or invoke a provider.
