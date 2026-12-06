# ADR 0346: Give RunPod adapter operations a domain owner

## Status

Accepted

## Context

`provider_adapter.py` is the Modal/FastAPI composition root. It also contained
RunPod-specific credential reads, fixed-path selection, owner/plan binding,
one-use submission claims, and provider handle checks. Those rules had only a
source-pattern guard inside the general adapter packaging suite, so changing
the generic HTTP composition module could also change RunPod execution policy.

## Decision

`provider_adapter_runpod.py` owns the RunPod adapter operation contract:
fixed endpoint/catalog paths, exact argument shapes, owner and plan binding,
one-use create claims, saved receipts, and provider job matching. It is the
only Modal adapter module that reads `RUNPOD_API_KEY`.

`provider_adapter.py` remains the composition root. It authenticates the Sites
delegation, passes the verified owner and arguments to the RunPod owner, and
retains response sizing and public error mapping. `runpod_relay.py` remains
the bounded HTTP transport; it does not decide which RunPod operation is
authorized.

## Consequences

- RunPod lifecycle policy can be reviewed and tested without initializing
  Modal or FastAPI.
- The adapter composition root no longer owns RunPod credentials or provider
  idempotency rules.
- Provider behavior remains unchanged; tests exercise exact create replay,
  rejection before claim, owner/job binding, and fixed catalog routing.
- The Modal architecture graph grows by one domain module and its explicit
  imports; the graph-count guard records that change.
