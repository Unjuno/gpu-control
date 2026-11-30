# ADR 0084: one owner for RunPod Pod ID path encoding

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The RunPod REST v1 and v2 clients each rejected empty or whitespace-containing
Pod IDs and URL-encoded valid IDs before placing them in a request path. These
rules define the same path-segment boundary. Maintaining two copies risks
different validation or escaping behavior across API versions.

## Decision

`gpu_control.providers.runpod_pod_id.encode_runpod_pod_id` owns the shared
required-value check, whitespace rule, and path-segment encoding. Both REST
clients call it and provide their existing `RunPodV2Error` factory, preserving
the public error type and messages. API-version-specific response parsing,
routes, and other provider semantics remain in their respective clients.

An AST regression test ensures neither client reintroduces a local `_pod_id`
parser. This is a code-ownership guard, not a proof of all URL safety properties.

## Consequences

- Both RunPod API versions share one Pod ID encoding rule.
- Existing provider errors and encoded request paths remain compatible.
- The helper receives an error factory to avoid importing API-version modules
  into the shared leaf and creating a dependency cycle.
- API-version-specific HTTP contracts remain separate.
