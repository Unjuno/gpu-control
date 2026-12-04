# ADR 0079: Keep workload payloads independent from control-plane packages

## Status

Accepted

## Context

Workload source is separately staged or packaged and executes as user/provider
payload code. Importing the trusted control-plane packages would couple
workload behavior to host internals and weaken the boundary between policy and
untrusted execution code.

## Decision

Python sources under `workloads/` and
`sites/gpu-control-sites/modal/provider_runtime/workloads/` must not import
top-level `gpu_control`, `gpu_gateway`, or `gpu_control_sites` packages. The
repository package-boundary test enforces the rule with an AST scan and a
synthetic regression case that covers absolute and relative imports.

## Consequences

- Workloads consume their explicit payload inputs and provider/model libraries,
  not control-plane internals.
- New control-plane behavior must be passed through a bounded workload contract
  rather than imported by payload code.
- This static import rule does not sandbox execution or establish that a
  deployed provider applies runtime isolation correctly.
