# ADR 0057: Partition worker recovery tests by lifecycle contract

**Status:** Accepted
**Date:** 2026-11-30

## Context

`test_worker_recovery.py` combined durable result persistence, cleanup retry,
lease fencing, timeout/cancellation recovery, and artifact persistence failure.
It also imported a plan builder from another test module. The seven tests were
not included in the Gateway API CI selection.

## Decision

Keep result/cleanup recovery in the existing module. Move claim fencing and
timeout/cancellation into focused modules. Import the plan builder directly
from `local_admission_test_support`; tests must not depend on another test
module. Add all three suites to the dependency-installed Gateway API CI job.

## Consequences

- Recovery contracts have focused entry points for state, ownership and cleanup.
- The seven existing tests and assertions remain unchanged.
- Gateway CI executes the worker recovery path and guards its shared test input.
