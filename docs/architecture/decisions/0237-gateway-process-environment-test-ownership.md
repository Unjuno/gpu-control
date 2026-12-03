# ADR 0237: Give Gateway process-environment ownership tests a focused module

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Gateway test organization

## Context

`test_configuration_ownership.py` combined Settings parsing and deployment
configuration with tests for the test-only AST scanner that finds process
environment access and proves the process wrapper is the only reader in its
domain. The scanner checks alias forms and therefore has its own regression
surface.

## Decision

Move the process-environment access ownership, wrapper, alias, and scanner
contracts into `test_process_environment_ownership.py`. Keep scanner
implementation in `configuration_environment_test_support.py`, shared with
other ownership tests. Add the focused module to the Gateway API contract
manifest; preserve every assertion and the test-module assignment guard.

## Consequences

Contributors can run process-environment access checks independently of
Settings parsing and deployment-template tests. The scanner implementation
remains single-owner, and routine CI still assigns every test module exactly
once. This changes tests only; process-environment behavior is unchanged.

## Verification

The focused process-environment and configuration modules pass together, and
the Gateway test-manifest contract verifies the new module's CI assignment.
