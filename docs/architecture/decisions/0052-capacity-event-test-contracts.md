# ADR 0052: Partition capacity-event tests by contract

**Status:** Accepted
**Date:** 2026-11-30

## Context

The 812-line `test_capacity_event_state.py` combined four separately changing
contracts: durable state validation, journald cursor polling and recovery,
outbox delivery/retry, and the bridge CLI. A change to one boundary required
agents to navigate unrelated cases, while CI did not invoke this module.

## Decision

Keep the existing state test path for persistence and state-machine behavior.
Move polling/reconciliation, delivery, and CLI cases into dedicated modules.
Put only the shared event builder and small fakes in a non-test helper module;
tests do not import one another. Preserve every existing test function and
its behavior, and explicitly run all four modules in Gateway CI.

## Consequences

- Each contract can be changed and reviewed independently.
- Shared test data has one owner without turning test modules into dependencies.
- The test-module guard continues checking top-level test-name collisions.
- The historical suite's prior omission from Gateway CI is corrected.
