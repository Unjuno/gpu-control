# ADR 0292: separate RunPod architecture guards

**Status:** Accepted for the source candidate

## Context

`test_provider_architecture.py` mixed thirteen RunPod-specific ownership and
boundary guards with four general provider, lifecycle, and result-policy
guards. The shared module made unrelated RunPod and core-contract work contend
for the same test file and obscured which changes belonged to each contract.

## Decision

Keep the general provider/lifecycle/result guards in
`test_provider_architecture.py` and move the RunPod-only guards into
`test_runpod_architecture.py`. Preserve every test function and body. Both
modules remain part of the normal root pytest suite; no test is disabled or
weakened.

## Consequences

RunPod contract changes have a focused architecture-test owner and can be
validated independently. General provider and result-contract tests remain
separate from RunPod-specific rules. This changes test organization only, not
runtime behavior or public contracts.
