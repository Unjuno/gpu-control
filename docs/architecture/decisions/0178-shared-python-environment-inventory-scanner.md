# ADR 0178: Share the Python environment inventory scanner

## Status

Accepted

## Context

Configuration ownership and CI workflow security each need to discover Python
environment reads. Two test modules implemented separate AST scanners for
`os.environ`, `os.getenv`, import aliases, and literal subscripts. Independent
parsers could disagree about which names a documented owner actually reads.

## Decision

Keep one test-only scanner in `tests/_architecture_support.py`. Callers may
identify a function whose second positional parameter is an environment
mapping, as with `validate_event(event, env, policy)`. The scanner follows
simple import and assignment aliases and reports dynamic keys explicitly.
It is an inventory aid, not a complete Python data-flow analyzer or a security
proof.

## Consequences

- Environment ownership checks share one interpretation of common access
  forms.
- Behavior fixtures protect imported aliases, assignment aliases, mapping
  parameters, and dynamic-key reporting.
- The implementation remains test support and adds no runtime dependency.

## Validation

Run configuration ownership, workflow security, ADR-link, and Project Checks
runner tests.
