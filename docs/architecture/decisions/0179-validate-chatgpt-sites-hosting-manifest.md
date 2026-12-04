# ADR 0179: Validate the ChatGPT Sites hosting manifest

**Status:** Accepted; source implemented
**Date:** 2026-12-01

## Context

The built artifact validator checked that `.openai/hosting.json` was copied
unchanged and syntactically valid JSON, but did not verify its project kind,
storage binding aliases, or enabled capability. The Worker uses `DB` and
`BUCKET`; mismatched metadata could produce a package that builds while
pointing at a different deployment contract. This product is hosted through
ChatGPT Sites metadata, not a Wrangler deployment.

## Decision

Keep `.openai/hosting.json` as the sole checked-in authority for the Sites
project ID, D1 alias `DB`, R2 alias `BUCKET`, and MCP capability. During
artifact validation, require the exact four-key manifest shape, a Sites
project identifier, and those canonical binding/capability values. Continue
requiring byte-for-byte source-to-artifact identity. Do not add Wrangler
configuration to represent this deployment.

## Consequences

- A malformed or drifted hosting manifest fails the normal Site artifact
  validation path.
- The repository does not claim that hosted D1/R2 resource IDs, secrets,
  environment revisions, or deployment state match the source metadata.
- Sites manifests and external platform state remain separate inventory
  layers under A11.
