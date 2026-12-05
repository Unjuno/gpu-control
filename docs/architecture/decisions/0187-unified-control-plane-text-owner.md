# ADR 0187: One owner for trimmed control-plane text

## Status

Accepted.

## Context

ADR 0186 centralized the bounded lexical contract used by execution, result,
provider, and RunPod control-plane modules. The paid-execution and
human-authorization modules still implemented the same empty-value,
surrounding-whitespace, and ASCII control-character checks locally. Those
callers have no established maximum length, so choosing an arbitrary bound
would change their accepted input contract.

## Decision

Extend `gpu_control.text_contract.require_control_text` to accept an optional
maximum length. When omitted, it applies only the shared trimmed/nonempty and
control-character contract. When supplied, it also enforces that exact bound.
Execution, results, provider control, RunPod reconciliation, paid
authorization, and human authorization all delegate lexical checks to this
owner while keeping their domain exception type, error text, field meaning,
and field-specific length limits.

Text validators with materially different accepted languages remain local.
In particular, repository-security text validation is not changed by this
decision.

## Consequences

- The Python control-plane has one implementation for the shared trimmed text
  and ASCII control-character rule, with optional field bounds.
- Existing callers do not gain an invented maximum length.
- Domain-level behavior and authorization policy remain with their current
  owners.
- An AST ownership test prevents duplicate lexical implementations in the
  migrated modules.
