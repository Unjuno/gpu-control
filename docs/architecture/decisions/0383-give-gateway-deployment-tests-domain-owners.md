# ADR 0383: Give Gateway deployment tests domain owners

## Status

Accepted

## Context

`gateway/tests/test_deploy_units.py` had accumulated checks for four distinct
deployment contracts: systemd service units, environment-template values,
worker-image contents, and the Caddy reverse-proxy template. Only the first
contract was represented by the module name and its earlier capacity-monitor
split. Keeping the unrelated assertions there obscured which tests a change to
each deployment boundary should run.

## Decision

Keep service identity, environment-file attachment, privilege, sandboxing,
systemd verification, and timer wiring assertions in `test_deploy_units.py`.
Move shared environment-template values to
`test_deployment_environment_ownership.py`, worker-image dependencies and
packaging to `test_provider_runtime_compat.py`, and Caddy template security
assertions beside the opt-in Caddy integration test. Assign that Caddy module
to routine provider-runtime CI; its real-container test remains explicitly
opt-in and skipped unless its environment flag is set.

## Consequences

- Each static assertion is runnable with the test owner for its deployment
  boundary, while existing assertions and runtime behavior remain unchanged.
- Gateway test manifests continue assigning every test module exactly once.
- The Caddy module's static configuration contract runs in routine CI; the
  disposable Docker integration still requires explicit opt-in.
- The systemd suite remains the owner of service-unit and host execution
  boundaries, including environment-file isolation.
