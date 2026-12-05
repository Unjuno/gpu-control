# ADR 0341: Split RunPod v2 HTTP client tests

## Status

Accepted for the isolated A546 refactoring batch.

## Context

`tests/test_runpod_v2.py` mixed fixed plan/payload validation and provider
identity checks with HTTP transport behavior, bearer authentication, response
decoding, and provider error handling. The two groups change for different
reasons and benefit from focused review and execution.

## Decision

- Keep fixed plan, payload, completion, and provider identity cases in
  `test_runpod_v2.py`.
- Move HTTP client request/response and authorization-boundary cases to
  `test_runpod_v2_client.py`.
- Give both suites one deterministic plan builder in
  `runpod_v2_test_support.py`; keep HTTP response fakes with the client tests.
- Register the new client test module in the offline RunPod gate fixture and
  rely on the repository's full Python pytest workflow for CI execution.
- Preserve test names, assertions, and runtime behavior.

## Consequences

Contributors can review transport and provider-plan contracts independently.
The shared builder remains specific to RunPod v2 tests, and no generic fixture
framework or production abstraction is introduced. This organization does not
enable the parked RunPod allocation path or alter external contracts.
