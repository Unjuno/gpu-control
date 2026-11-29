# ADR 0030: Give persisted control-plane JSON decoding one owner

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** Python execution plans, lifecycle records, result manifests, and
  provider result captures.

## Context

The four persisted contract modules each decoded JSON objects and rejected
duplicate keys. Their byte ceilings and public error classes differed, but
the object decoding algorithm had four independent implementations.

## Decision

- `gpu_control.json_object` owns duplicate-key rejection, object-shape checks,
  optional UTF-8 byte-limit checks, and JSON syntax decoding.
- Approved execution plan input uses a 64 KiB ceiling. Its exact schema and
  per-field bounds keep every valid current plan comfortably below that limit.
- Contract modules keep their own size policy and translate the shared parser
  error into their established public error types.
- An architecture test prevents these four contract modules from calling
  `json.loads` directly.

## Consequences

- Execution plans, lifecycle records, result manifests and provider captures
  share one unambiguous object decoder.
- Existing per-contract size limits and user-facing error messages remain at
  their domain boundaries; runpod log markers and workload result payloads
  remain separate byte-oriented contracts.
- Approved plan decoding now rejects an input above 64 KiB before parsing,
  closing the one previously unbounded persisted control-plane JSON path.
- The static guard covers the four named modules and direct `json.loads`
  calls; it does not prove dynamic decoding paths.

## Revisit when

- A persisted contract changes its byte ceiling or JSON wire format; or
- byte-oriented provider payloads become the same persisted control-plane
  contract and can be migrated without weakening their transport bounds.
