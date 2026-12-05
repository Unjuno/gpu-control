# ADR 0433: Isolate Worker domain dependency guards

The composite Worker architecture checker was the authority for provider
journal write ownership, contract-to-use-case dependency direction, and the
Worker entrypoint dependency boundary. Those checks describe one domain
dependency concern and are now owned by
`worker-domain-dependency-architecture-check.mjs`.

The composite checker still discovers the graph and invokes the focused
checker. This keeps one CI entrypoint while making the rules easier to locate,
review, and extend. Assertions and accepted dependency relationships are
unchanged.

This change affects architecture-check organization only. It does not change
runtime modules, database state, provider behavior, or external contracts.
