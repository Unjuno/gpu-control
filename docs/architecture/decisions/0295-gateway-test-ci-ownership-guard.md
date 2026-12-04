# ADR 0295: guard Gateway test-module CI ownership

**Status:** Accepted for the source candidate

## Context

The Gateway workflow explicitly names test modules. Adding a new module does
not automatically make CI run it, and the omission was only discovered by a
manual source-to-workflow comparison. A future test could therefore exist in
the repository without any pull-request job owning it.

## Decision

Extend the existing Gateway test-module contract guard to require each
`gateway/tests/test_*.py` module to appear in the Gateway CI workflow or in a
small explicit exemption map with the environmental reason. Reject stale
exemptions and workflow paths to missing modules.

## Consequences

New Gateway test modules cannot silently remain outside CI. Docker- and
operator-fixture-dependent acceptance tests remain excluded for clear,
reviewable reasons and must be moved into CI ownership when an appropriate
isolated environment is available.
