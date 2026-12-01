# ADR 0199: Give comma-separated Gateway settings one normalizer

Status: accepted

## Context

`Settings.from_environment()` parsed five list-valued settings with the same
operation: split a string on commas, trim each item, drop empty items, and
preserve the remaining order and duplicates. Repeating this comprehension
allowed normalization behavior to drift even though the fields share the same
input syntax. Their domain validation is different and should remain at each
field's existing owner.

## Decision

`_comma_separated_values()` owns only the shared lexical conversion. The
settings parser passes each configured string through this function for
allowed OIDC subjects, Hugging Face artifact repositories, Hugging Face Space
allowlists, trusted proxy CIDRs, and candidate-receipt signing key IDs.
Field-specific validation, duplicate policy, and error behavior remain in
`Settings.validate()` or the corresponding consumer.

## Consequences

- List ordering and duplicate preservation are unchanged; candidate-receipt
  key ID de-duplication remains owned by its separate projection.
- Empty segments and whitespace-only items continue to be ignored.
- A focused architecture test checks each configured field delegates to the
  normalizer and that comma splitting has one implementation in `config.py`.
- The helper is a source-level configuration utility; it does not create a new
  module or public API.
