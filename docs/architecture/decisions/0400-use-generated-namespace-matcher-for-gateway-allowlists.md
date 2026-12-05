# ADR 0400: Use the generated namespace matcher for Gateway allowlists

## Status

Accepted

## Context

Gateway runtime configuration validated Hugging Face artifact repository and
Space allowlists with a local regex identical to the generated cross-runtime
namespace grammar in `gpu_control.namespace_name`. This duplicated a lexical
business rule outside its canonical owner.

## Decision

`Settings._validate_provider_execution_configuration` uses
`is_namespace_name` for both Hugging Face allowlists. Existing duplicate-entry,
required-list, token, and stable error checks remain at the settings boundary.
The namespace ownership test includes `config.py` and exercises valid and
newline-rejected values through both settings paths.

## Consequences

- Gateway runtime allowlists and repository/source identifiers share one
  generated namespace matcher.
- Accepted and rejected values, error messages, and configuration fields are
  unchanged.
- This does not merge Hugging Face allowlist policy with other repository
  authorization rules.
