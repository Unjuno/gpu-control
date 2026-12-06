# ADR 0369: Use the shared JSON decoder in Project Control

## Status

Accepted

## Context

`project_control.runner` implemented its own duplicate-key and non-standard
constant hooks for issue commands, GitHub event/API responses, and job reports.
The runner already imports the reusable `gpu_control` package. Keeping another
syntax parser meant it could diverge on overflow numbers, UTF-8 handling, or
future JSON contract changes.

## Decision

Use `gpu_control.json_object.load_json_value` for Project Control runner JSON.
Translate shared decoder reasons at the runner boundary into its established
`duplicate_json_key`, `nonfinite_json`, and `invalid_json` rejection messages.
Keep caller-specific size limits and shape validation at their current owners.
Add the runner to the enforced JSON consumer contract. The separately isolated
container's generated `.execution.json` remains a tiny local parse boundary; it
is not part of the host runner's input surface.

## Consequences

- Project Control shares the repository's only JSON syntax decoder.
- Existing runner-facing rejection categories remain stable.
- Numeric overflow is now rejected as non-finite input before downstream
  schema-specific validation.
