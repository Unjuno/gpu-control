# ADR 0324: Give Modal configuration AST scanning one owner

## Status

Accepted

## Context

The Modal configuration ownership test had two separate AST implementations
for resolving `os.environ` aliases. One found statically named setting reads,
while the other found calls that hand the complete process environment to
another function. Each maintained its own import and assignment traversal, so
new alias forms could be accepted by one ownership boundary and missed by the
other. The test module also combined configuration dataflow checks with
independent app/resource declaration checks.

## Decision

`test_configuration_support.py` owns the shared AST inspection for Modal
configuration tests. One alias-resolution pass identifies `os`, `environ`,
and `getenv` names; the scanner then reports named reads and whole-environment
handoffs. `test_configuration_ownership.py` remains the authority for the
setting-owner and handoff-owner maps. App, resource, and Secret declaration
contracts live in `test_modal_resource_ownership.py`. The setting scan covers
literal access forms and filtered child-process environment projections, and
does not claim dynamic-key dataflow coverage.

## Consequences

- Adding an alias form updates one scanner instead of two similar traversals.
- Existing exact setting and handoff owner maps continue to fail on missing,
  unexpected, duplicated, or misplaced readers.
- Configuration ownership and resource ownership are separately focused test
  modules; no runtime package, setting, or deployment changes.
