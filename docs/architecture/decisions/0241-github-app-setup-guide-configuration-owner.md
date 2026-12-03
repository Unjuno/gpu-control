# ADR 0241: Give the GitHub App setup guide URL to configuration

## Status

Accepted

## Context

The setup-guide URL is used by connection tools and owner-training capability
responses whenever server-side GitHub App configuration is missing. It was
exported from `github_app_connection.js`, even though connection orchestration
does not own deployment configuration. That made `owner_training_capabilities.js`
depend on the connection lifecycle module just to render a setup instruction.

## Decision

`github_app_configuration.js` owns the canonical setup-guide URL alongside the
configuration checks it explains. Connection orchestration, GitHub tools, and
owner-training capabilities import the URL from that configuration owner.
Connection orchestration does not export the URL.

## Consequences

- All callers use one constant for the same setup guide.
- Capability projection no longer imports a connection lifecycle module.
- The structural architecture test prevents the URL from drifting back into the
  connection module or the old dependency direction.
- No public MCP schema, URL value, runtime behavior, or deployment setting
  changes.
