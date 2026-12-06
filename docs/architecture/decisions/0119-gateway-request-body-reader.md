# ADR 0119: Gateway request-body reader

- **Status:** Accepted
- **Date:** 2026-12-01
- **Scope:** bounded JSON and form decoding for Gateway HTTP routes

## Decision

`gpu_gateway.http_inputs.RequestBodyReader` owns request-body byte limits,
strict JSON decoding, JSON content-type validation, form decoding, and duplicate
form-field rejection. The Gateway creates one reader from the configured
request-size limit and passes that owner to HTTP consumers. The MCP transport
uses the same reader contract. Delegated Sites requests use `raw_json_body` so
the signed bytes and decoded payload come from one read and the same parser.

## Rationale

`app.py` previously implemented body streaming, JSON duplicate-key and constant
rejection, and form parsing inline. That made application composition the
authority for a separate transport concern and required MCP transport to take
an application-owned parser callback. A dedicated reader centralizes those
rules and removes that dependency inversion without adding another parsing
implementation.

## Consequences

- JSON and form routes share one byte limit and content-type/error contract.
- Delegated request signature verification continues to use the exact raw
  request bytes.
- Authentication/OAuth request handling, MCP, and Sites delegation keep their
  existing public behavior; JSON-RPC semantics remain in `protocol.py`.
- The focused tests run in the explicit Gateway CI job.

## Verification

The full Gateway suite, request-reader and boundary tests, package-boundary
acyclicity and dependency-direction checks, compileall, and `git diff --check`
pass at source `4ccadeca7adaaadc5d798120fe0e1f9c95d7d30d`. Exact-head checks pass:
CI `46497243939`, Project bridge `46497243934`, and Gateway contracts
`46497243960`. This is source validation, not a deployment or experiment
execution claim.
