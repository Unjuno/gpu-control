# ADR 0159: refresh the measured module-size inventory

**Status:** Accepted for the source candidate

## Context

The repository map's module-size inventory still described a November
candidate. Subsequent ownership refactors substantially changed the size of
Worker dispatch, lifecycle, and Gateway Store modules, so the recorded values
no longer supported current decomposition decisions.

## Decision

Refresh the selected large-module and test-suite line counts against the latest
PR #82 code head alongside the graph snapshot. Record the source head and keep
the inventory as an investigation aid, not a size-based extraction rule.

## Consequences

Architecture discussions can compare the current bounded contexts using
reproducible measurements. Updating counts does not imply that any large file
must be split.
