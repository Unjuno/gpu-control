# ADR 0063: Derive the Modal canary route from workload registration

**Status:** Accepted  
**Date:** 2026-11-30

## Context

The fixed Modal canary route is registered in `workload_registry.py`, but the
adapter backend repeated its App and function names. The isolated `gpu_canary`
deployment source separately declares the Modal App and Python function. Its
image intentionally does not import the adapter/control-plane modules, so
directly sharing a Python module would couple deployment packaging to control
plane internals and change the isolated image boundary.

## Decision

`provider_adapter_core.py` exposes the canary's `provider_resource_id` from the
workload registry. `modal_gpu_backend.py` derives the App and function lookup
from that identity. A source contract checks the derived route against the
Modal App name and function declared in `gpu_canary.py`.

The deployment source keeps its local literal because it is a separately
packaged boundary. The contract makes the required equality executable without
adding the control-plane registry to the canary image.

## Consequences

- The adapter dispatch and user-visible registered route share the registry
  value as their runtime authority.
- The isolated Modal deployment stays independent of the adapter package.
- A route rename is safe only when the registered route and app declaration
  are updated together; CI detects drift before deployment.
- Source equality does not prove the Modal app is currently deployed.
