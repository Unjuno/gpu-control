# ADR 0030: Give Python control-plane JSON decoding one owner

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** Python execution plans, lifecycle records, result manifests,
  provider result captures, and authenticated provider-result bytes.

## Context

The four persisted contract modules each decoded JSON objects and rejected
duplicate keys. Their byte ceilings and public error classes differed, but
the object decoding algorithm had four independent implementations.

## Decision

- `gpu_control.json_object` owns duplicate-key rejection, object-shape checks,
  UTF-8 decoding, optional byte-limit checks, and JSON syntax decoding for
  string and byte inputs. It exposes structured failure reasons so domains can
  preserve their error contracts.
- Approved execution plan input uses a 64 KiB ceiling. Its exact schema and
  per-field bounds keep every valid current plan comfortably below that limit.
- Contract modules keep their own size policy and translate the shared parser
  error into their established public error types.
- RunPod log results and Orbitune result acceptance use the same byte decoder
  after their existing marker-size and authentication checks. Their distinct
  envelopes, byte bounds, schema rules, and public errors remain at their
  respective boundaries.
- An architecture test prevents the persisted contract modules and the two
  authenticated byte-result decoders from calling `json.loads` directly.

## Consequences

- Persisted plans, lifecycle records, result manifests, provider captures, and
  authenticated RunPod/Orbitune result bytes share one unambiguous object
  decoder.
- Existing per-contract size limits and user-facing error messages remain at
  their domain boundaries. RunPod log markers and workload result payloads
  remain separate authenticated contracts while sharing the low-level decoder.
- Approved plan decoding now rejects an input above 64 KiB before parsing,
  closing the one previously unbounded persisted control-plane JSON path.
- The static guard covers the six named contract modules and direct
  `json.loads` calls; it does not prove dynamic decoding paths.

## Revisit when

- A contract changes its byte ceiling or JSON wire format; or
- a new payload format cannot use the shared low-level decoder without
  weakening its transport bounds or public error contract.
