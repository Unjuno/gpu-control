# ADR 0141: parse Gateway boolean settings strictly

## Status

Implemented at source `5f12eff7`; exact-head checks pass at `6d67991f`. PR #72
remains open and unmerged.

## Context

`Settings.from_env()` previously interpreted boolean switches by comparing
their value to the lowercase string `"true"`. Any other explicit value,
including a typo such as `"tru"` or an empty assignment, silently became
`False`. This made a malformed configuration indistinguishable from an
intentional disabled feature.

## Decision

Use one parser for every Gateway boolean environment setting. An unset value
returns its declared default. An explicit value is stripped and compared
case-insensitively with `true` or `false`; all other values raise a
configuration error naming the setting but never echoing its value. An AST
contract ensures each boolean assignment in `Settings.from_env()` uses this
parser.

## Consequences

- Existing lowercase `true` and `false` deployment values keep their meaning.
- Case and surrounding whitespace are accepted consistently.
- Misspellings and blank assignments fail startup instead of silently
  disabling provider or hosted behavior.
- The parser is local to the Gateway Settings owner; it does not create a
  cross-runtime configuration framework.

## Validation

Focused configuration and key suites, the full Gateway suite,
package-boundary checks, compileall, and `git diff --check` pass locally.
Exact-head checks pass: Gateway `46526533066`, Project bridge `46526532924`,
and CI `46526533078`.
