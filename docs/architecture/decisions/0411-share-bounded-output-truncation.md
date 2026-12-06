# ADR 0411: Share bounded UTF-8 output truncation

## Status

Accepted

## Context

`sites/gpu-control-sites/modal/provider_runtime/contracts.py` owns the provider
runtime's bounded UTF-8 output reader used by the Kaggle adapter. The legacy
Gateway's `gpu_gateway/backends.py` carried a byte-for-byte duplicate for Modal
Sandbox stdout and stderr. Both functions cap retained bytes and return whether
the output was truncated, including replacement decoding when the byte limit
cuts a multibyte character.

The architecture map already names the provider runtime helper as the shared
owner. Keeping a second Gateway implementation contradicted that ownership and
allowed its byte-boundary behavior to drift.

## Decision

Gateway imports `bounded_text` from its canonical private provider-runtime
namespace. `gpu_gateway.backends` retains the imported name for its existing
in-repository consumer, but owns no copy of the algorithm. The Gateway
contract test asserts object identity with the provider-runtime implementation
and exercises the existing bounded-output behavior.

## Consequences

- One implementation owns bounded UTF-8 output truncation across the provider
  runtime and Gateway Modal backend.
- Gateway already packages and loads the canonical provider runtime; no new
  dependency or runtime service is introduced.
- `ModalSandboxBackend` keeps its existing output limits and result shape.
- The import makes the existing Gateway-to-provider-runtime dependency
  explicit at the backend boundary; that dependency is already part of the
  Gateway image and provider registry.
