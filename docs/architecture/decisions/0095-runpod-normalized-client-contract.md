# ADR 0095: type the shared RunPod lifecycle against a normalized client

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The shared `RunPodAdapter` stored a concrete `RunPodV2HttpClient` even though
the REST v1 adapter supplies `RunPodV1HttpClient` and both clients already
normalize their transport to the Pod operations used by the lifecycle. This
made the common lifecycle depend on one transport's Python type.

## Decision

`runpod_client.py` defines the structural `RunPodClient` protocol for create,
get, and terminate operations. `RunPodAdapter` depends on that protocol. The
REST v1 and V2-current adapters retain their concrete client annotations.
Version-specific HTTP, response, pagination, and price contracts remain owned
by their existing modules.

## Consequences

- The common lifecycle expresses only the client operations it consumes.
- Both supported REST clients are checked against the protocol in tests.
- This is a typing and dependency-direction change; it adds no new runtime
  provider behavior or allocation path.
