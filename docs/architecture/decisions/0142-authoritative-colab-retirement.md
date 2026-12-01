# ADR 0142: make Colab retirement authoritative

## Status

Accepted for A243. The full Sites suite and all nine exact-head checks pass at
`8868a961b7106e4e7c793c1340da0bba799019a4`.

## Context

The four-provider product decision retires Google Colab from execution, but
the shared architecture backlog on the Colab retirement branch still called
for integrating its hosted MCP and eventually proving a Colab GPU run. The MCP
contract also kept four hidden Colab schemas and descriptions even though
discovery omitted them and the request handler rejected those names.

## Decision

The active providers are Modal, Kaggle, Hugging Face Hub/ZeroGPU, and RunPod.
Remove retired Colab names from the active MCP schema and tool-annotation
catalog. Keep the narrow dispatch rejection that returns `PROVIDER_RETIRED` to
cached clients, plus owner-scoped, read-only access to historical Colab run
and artifact records. Preserve applied migrations and do not revoke Google
credentials or remove Google-side resources as part of this source change.
Mark the old Colab integration and live-run plan as historical in the
architecture backlog.

## Consequences

- New discovery and internal tool contracts expose no Colab operation.
- Existing clients with cached retired tool names get a clear retirement error.
- Historical results remain readable without provider calls or credential
  revocation.
- This source decision does not establish that hosted Google runtimes,
  sessions, or credentials have been inventoried or removed.
