# ADR 0056: Partition local-admission tests by contract

**Status:** Accepted
**Date:** 2026-11-30

## Context

`test_local_admission.py` combined policy parsing/admission, plan identity,
worker-time policy and registry revalidation, and artifact/result binding. It
was a 541-line suite absent from Gateway CI.

## Decision

Keep policy admission in the existing path. Move plan identity, worker
revalidation, and result binding into separate modules. Keep the common plan
and policy builders in one test-support module, and run all four suites in the
Gateway API contract CI job.

## Consequences

- Each local-execution boundary has a focused test entry point.
- The original 18 test functions and assertions remain unchanged.
- Gateway CI now protects the local CPU admission path against regression.
