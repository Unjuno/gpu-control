# ADR 0077: Give MCP tool-surface tests a protocol owner

## Status

Accepted

## Context

The Gateway test module for provider capabilities also contained assertions for
the public MCP tool list, scope-based tool visibility, legacy aliases, and
protocol-version output negotiation. Those behaviors belong to the protocol
surface and can change independently of provider readiness or resource
selection.

## Decision

`gateway/tests/test_tool_surface.py` owns those public MCP discovery and
negotiation contracts. Provider capability behavior remains in
`test_experiment_api_capabilities.py`. The Gateway API contract CI job runs both
modules.

## Consequences

- Contributors can find protocol-surface regressions without reading provider
  readiness scenarios.
- The assertions and production imports are unchanged; this decision changes
  test ownership only.
- The protocol module is a focused contract boundary, not a generic test
  framework or a claim that the legacy Gateway is a production deployment.
