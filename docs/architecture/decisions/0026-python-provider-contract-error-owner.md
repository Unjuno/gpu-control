# ADR 0026: Keep provider contract errors in the provider contract module

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** reusable Python provider adapter and lifecycle modules.

## Context

`ProviderContractError` describes a violation of the provider adapter
contract, but it was defined by `providers/controller.py`, an orchestration
module. Provider finalization imported the error from that controller, making
the lower-level provider lifecycle depend on orchestration for a shared
contract concept.

## Decision

`providers/base.py` owns `ProviderContractError` alongside the provider
protocol and shared snapshots. Provider orchestration and finalization import
the type from that contract module. `controller.py` continues to import and
re-export the same class object so existing imports and exception handlers
remain compatible.

The package-boundary tests also guard the reusable core's explicit runtime
imports between implementation modules against cycles. This check omits
package `__init__.py` API aggregation modules and imports under
`TYPE_CHECKING`; it does not analyze dynamic imports, aliases, or Gateway
modules and is not proof that every Python import path is acyclic.

## Consequences

- Provider finalization no longer imports its shared exception through the
  orchestration layer.
- Existing imports from `gpu_control.providers.controller` keep class identity.
- A concrete cycle path is reported if the guarded implementation graph gains
  a runtime import cycle.
- Package-initializer and type-only import edges remain outside this guard's
  declared scope.

## Revisit when

- A new provider-wide contract concept is placed in an orchestration module;
- package initializer imports become implementation-bearing rather than API
  aggregation; or
- Gateway import layering receives an equivalent explicit graph check.
