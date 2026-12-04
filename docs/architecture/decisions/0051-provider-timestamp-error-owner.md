# ADR 0051: Share provider-boundary timestamp error mapping

**Status:** Accepted
**Date:** 2026-11-30

## Context

The provider lifecycle controller and result finalization each formatted UTC
timestamps through the core codec and translated `UtcTimestampError` into the
same `ProviderContractError` messages.

## Decision

Expose `format_provider_utc_timestamp()` next to `ProviderContractError` in
`gpu_control.providers.base`. Both contract consumers use this adapter. Keep
the canonical UTC syntax and datetime checks in `gpu_control.utc_timestamp`;
the provider base module only maps its error into the provider contract.

## Consequences

- Provider boundaries share one stable error mapping for invalid datetime and
  non-UTC inputs.
- The existing field label and exception type remain unchanged.
- A package-boundary test rejects local formatter copies.
