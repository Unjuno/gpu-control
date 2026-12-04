# ADR 0290: RunPod cloud-choice owner

**Status:** Accepted for the source candidate

## Context

REST v1, REST v2, catalog selection, and catalog pricing evidence each defined
or checked the same two RunPod cloud values, `SECURE` and `COMMUNITY`. The
boundaries use different error messages, and REST v2 also accepts cloud input
for its catalog query.

## Decision

`runpod_contracts.RUNPOD_CLOUDS` and `require_runpod_cloud` are the sole owner
of the allowed cloud set and its type-safe validation. Each boundary supplies
its existing message. Pricing availability, secure-volume requirements, and
exact datacenter behavior remain separate policies.

## Consequences

All RunPod request and catalog evidence boundaries use the same enum without
duplicating allowed values. Invalid non-string input fails with the existing
domain error instead of leaking a membership `TypeError`.
