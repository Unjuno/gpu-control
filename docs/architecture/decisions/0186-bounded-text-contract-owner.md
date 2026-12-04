# ADR 0186: One owner for bounded control-plane text

## Status

Accepted.

## Context

Execution plans, provider controller responses, RunPod reconciliation evidence,
and result metadata used the same lexical checks for trimmed, bounded text:
non-empty strings, no surrounding whitespace, a caller-supplied maximum length,
and no ASCII control characters or DEL. The implementations were duplicated
across five modules, so a boundary change could reach different provider paths
at different times.

Each domain still has a distinct public exception type and field-specific
error messages. Some other text fields have different contracts, such as
unbounded identity inputs or canonical lowercase identifiers.

## Decision

`gpu_control.text_contract.require_bounded_text` is the single owner for this
exact lexical rule. Callers provide their maximum length and domain exception
class. Domain modules keep their semantic wrappers where they add field meaning
or compose the value into a larger contract; duplicate character and length
validation is removed.

Only current exact-semantics callers migrate: execution plans, result text,
provider controller responses, provider finalization job IDs, and RunPod
reconciliation identifiers. Other text checks remain local when their accepted
language differs.

## Consequences

- One implementation owns trimming, length, and control-character rules for
  the migrated fields.
- Existing domain error classes and messages remain stable.
- The package-boundary test prevents the same rule from being copied back into
  the migrated modules.
- No MCP/provider schema, persistence, authorization, or runtime behavior is
  intentionally changed.
