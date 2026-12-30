# ADR 0008: RunPod owner-selected execution contract

- **Status:** proposed; implementation and release gates remain open.
- **Date:** 2026-11-28
- **Scope:** run the owner's pinned GitHub experiment on RunPod Serverless from
  the same ChatGPT/Sites lifecycle used by other providers.

## Context

The existing RunPod Sites route is an endpoint-scoped, fixed-workload GPU
canary. The user's product goal requires running the selected repository's
declared experiment code on an actual RunPod GPU. The fixed canary is not
evidence that arbitrary owner-selected source is executable or safe there.

RunPod's current Serverless documentation describes workers as custom Docker
containers deployed to an endpoint. Queue-based endpoints process handler jobs
and document automatic retries on failure; the per-request job policy exposes
`executionTimeout` and `ttl`. The current Sites integration verifies a fixed
endpoint image and sends bounded per-job timeout and TTL, but it has no
owner-selected execution adapter or evidence for the isolation properties of
such a runtime. RunPod queue result retention is also finite, so GPU Control
must persist results and artifacts in its own store before that window expires.

The fixed-canary plan estimates 725 seconds using RunPod's documented default
420-second initialization timeout, the submitted 300-second job TTL, and the
configured 5-second idle timeout. It does not read or bind the live endpoint's
`workers.initTimeout` or retry policy. Therefore this is an estimate, not a
provider-side charge ceiling. A larger endpoint initialization timeout, worker
restarts, or automatic retries can raise actual charges. GPU Control's $1.00
reservation is only an internal admission/accounting boundary and cannot stop
RunPod billing. The plan labels this distinction explicitly and refuses to
call the estimate a hard cap. A true per-run cap requires a provider-enforced
maximum across initialization, execution, idle and all retry attempts.

## Proposed contract

1. Keep ChatGPT Sites as the sole product-facing lifecycle and owner ledger.
   The agent selects an authorized repository, pins the commit, and carries
   registration/run IDs internally. Provider-specific payloads remain inside
   the adapter.
2. Use a GPU Control-owned, immutable RunPod worker image. Never accept an
   owner-provided Dockerfile, image, shell command, credential, network policy,
   or resource limit. The worker accepts only a strict versioned execution
   envelope bound to the Sites owner, exact commit, plan fingerprint, GPU,
   runtime and cost ceiling.
3. Before enabling owner code, prove a per-job execution boundary that prevents
   repository code from reading provider/control-plane credentials or another
   job's source, state, result, and artifacts. Prove bounded CPU, memory,
   GPU, runtime, output and network behavior. If the endpoint reuses a worker,
   demonstrate that prior job processes and writable state cannot affect the
   next job; otherwise require a verified one-job worker lifecycle.
4. Treat a lost submit response and provider retry separately. The same
   owner-bound run must not create duplicate GPU allocations or produce
   unaccounted billed attempts. Establish RunPod's exact retry behavior and
   bind observed endpoint initialization and idle settings. Until a
   provider-enforced maximum covers every attempt, the signed plan must call
   the amount an estimate, not a maximum provider charge.
   Never blindly resubmit an ambiguous request.
5. Persist terminal status, bounded metrics, checkpoint/artifact bytes and
   immutable digests into GPU Control's durable owner-scoped ledger before
   provider result retention expires. Reconcile cancellation and cleanup from
   provider evidence; TTL alone does not prove artifact persistence.
6. Advertise RunPod owner-selected capability only when current endpoint
   configuration, image digest, authorization, provider-specific budget,
   idempotency/recovery behavior, isolation, result durability and cleanup
   have passed exact-head review and acceptance. A configured key or fixed
   canary does not satisfy this contract.

## Consequences

- The fixed canary must not be toggled into an owner-code worker. The separate
  `workloads/runpod-owner/isolated_runner.py` primitive constructs a fail-closed
  Bubblewrap namespace for staged code, restricts access to one GPU device,
  strips the ambient environment, installs only hash-locked local wheels inside
  the namespace, and stops the local process group on exit, cancellation, or
  timeout. The current primitive supports a Python 3.12 runtime. It does not
  create a RunPod job or prove that the
  provider permits the necessary namespaces, that the GPU is usable inside
  them, or that provider resources were released. Its admission remains closed.
- The unreleased `workloads/runpod-owner/serverless_handler.py` and its Docker
  image candidate validate source, dependency and plan bindings before they
  would run that primitive. The default worker deliberately blocks every job:
  no durable cross-worker execution claim or artifact-store callback is wired.
  Its present 7 MiB inline input limit is too small for ordinary GPU dependency
  bundles. Before release, provide authenticated large-input transport and
  durable checkpoint recovery, and verify them on the target endpoint. A
  CPU-only image smoke test is not a RunPod or GPU acceptance test.
- The RunPod Python SDK documents a startup `refresh_worker` option that asks
  for worker replacement after a job returns or is stopped. Any future worker
  must set it at startup, constrain concurrent execution, and independently
  observe provider termination; the SDK option is not by itself proof of
  cleanup, isolation, retry behavior, or an upper bound on billing.
- Any endpoint behavior that cannot enforce the required isolation or bounded
  billing is a capability blocker. Preserve the conversational journey and
  route only to a provider whose complete capability is currently supported;
  never disguise CPU or Modal execution as RunPod GPU execution.
- This ADR does not authorize credentials, admission changes, endpoint
  mutation, deployments, provider calls, or GPU allocation. Repository parked
  policy remains authoritative.

## Evidence

- [RunPod Serverless endpoint types](https://docs.runpod.io/serverless/endpoints/overview)
  documents queue-based execution and automatic retries on failure.
- [RunPod endpoint settings](https://docs.runpod.io/serverless/endpoints/endpoint-configurations)
  documents execution timeout, job TTL, worker scaling, initialization timeout
  and billing during worker initialization.
- [RunPod request handling](https://docs.runpod.io/serverless/endpoints/send-requests)
  documents request policy, result retention, `/retry`, and duplicate-job risk
  when resubmitting after a timeout or server error.
- [RunPod Python worker lifecycle](https://github.com/runpod/runpod-python/blob/main/docs/serverless/worker.md)
  describes `refresh_worker`, stopped jobs, and subprocess cleanup requirements.
- Repository evidence: `sites/gpu-control-sites/worker/runpod_provider.js`,
  `worker/runpod_plan.js` (models 725 seconds from documented defaults while
  exposing that endpoint overrides/retries are outside a hard cap),
  `worker/runpod_lifecycle.js`, and
  `policies/repository-state.yaml`.

## Standalone tensor evaluations

The December 30 candidate adds one explicit profile to the same submission,
claim, artifact and release protocol. A generated no-wheel evaluate-only plan
selecting a file ending in `_tensor.py` uses the shared tensor client protocol.
The exact path, source, generated lock and worker digest are part of the
approved inputs. The native path retains all namespace requirements. Neither
path retries a failed execution or switches to the other.

The supervisor starts with a fixed environment. A fresh child receives a
copy of the verified source and a single preallocated 8 KiB output. Before
opening repository code it changes root, closes inherited descriptors,
drops groups and all three UID/GID values, applies hard resource limits and
installs the shared default-deny syscall filter. It has no GPU device, network,
process creation or writable directory. The supervisor receives bounded frames
through pipes and launches only kernels compiled into the image. Every matrix
product counted in a successful receipt must have completed CUDA synchronization.
The count never comes from owner metrics. Preserve the distinction between
observed operations, whole-script utilization, final cost and verified release.

The CPU image test covers the child and pipes with a fixture device. The kernel
math tests compile the fixed arithmetic for a CPU. Neither proves real GPU use.
Accept a live evaluation only with a matching owner receipt, recomputed metrics
digest, synchronized operations and two independent idle observations followed
by confirmed input cleanup.

## Revisit when

- RunPod provides a documented configuration or runtime primitive that proves
  job isolation and retry/billing limits for this use case;
- a trusted disposable per-run worker can meet the same lifecycle without
  broadening credential scope; or
- the user explicitly changes the product requirement to permit a weaker,
  separately reviewed execution boundary.
