# Historical Colab decision record

> **Archived, not implementation guidance.** Google Colab is not a supported
> GPU Control provider. Do not configure OAuth, add Colab tools, or prepare,
> submit, reconcile, or suggest Colab execution. The source candidate rejects
> stale operation names and keeps only owner-scoped reads of existing records
> and artifacts. It has not been deployed; see [current project status](../STATUS.md).

## Why the integration was retired

Colab was considered as a hosted-MCP adapter for the same owner-bound ledger.
Its API did not expose a documented compute-unit balance or per-run USD quote,
and GPU Control could not constrain runtime network egress. Those limits could
not meet the product's current provider-specific cost, isolation, and execution
evidence requirements. The product now uses Modal, Kaggle, Hugging Face
Hub/ZeroGPU, and RunPod.

The former design required a separate Google OAuth connection, encrypted token
storage, owner-bound D1 operation records, run-owned runtime/session identities,
private R2 artifacts, and cleanup evidence. These components were removed from
the active route. Already-applied D1 migrations and historical owner-bound run
and artifact records remain. Source retirement did not revoke Google grants,
delete sessions, or stop external runtimes; their state was not independently
verified.

## Historical provenance

- [ADR 0011](decisions/0011-hosted-colab-mcp-provider.md) records the original
  hosted-MCP integration proposal. It is superseded by
  [ADR 0142](decisions/0142-authoritative-colab-retirement.md).
- Earlier implementation and security analysis remain in repository history.
  They describe a retired design and must not be used to restore its tools,
  configuration, provider selection, or execution path.
- The [retirement notice](../GOOGLE_COLAB_CLI.md) documents the current
  compatibility boundary and distinguishes standalone Google clients from
  GPU Control's run ledger and budget.
