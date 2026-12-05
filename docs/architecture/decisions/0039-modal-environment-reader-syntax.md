# ADR 0039: Recognize common Modal environment access syntax

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-30
- **Scope:** AST-based configuration owner checks for declared Modal
  environment settings.

## Context

The Modal owner scanner recognized `.get()` calls and literal
`os.environ["SETTING"]` reads. It did not recognize direct `os.getenv()` calls,
imports of `getenv`, or local aliases of `os.environ` and `os.getenv`. A new
reader could therefore bypass the declared owner table simply by using a
different common spelling.

## Decision

- The owner scanner recognizes literal `.get()` calls on `os.environ` and
  `environ` values, direct `os.getenv()` calls, imported `getenv`, and literal
  environment subscripts.
- Local assignments that alias `os.environ` or `os.getenv` are followed before
  scanning call/subscript sites.
- Reads of declared settings are compared with exact relative module paths in
  `SETTING_OWNERS`; unknown settings and dynamic keys are not inferred from
  values or hosted state.
- A synthetic source test exercises each supported spelling.

## Consequences

- The owner check rejects duplicate reads that switch among the common static
  environment access forms.
- The scanner remains a bounded AST check, not full Python data-flow analysis.
  Dynamic key construction, reflection, and arbitrary helper wrappers are out
  of scope and must be added explicitly if the runtime adopts them.

## Validation

The offline Modal configuration and adapter packaging suites include the
synthetic access-form regression and production owner-map scan. They do not
read secret values, hosted Modal settings, or invoke providers.
