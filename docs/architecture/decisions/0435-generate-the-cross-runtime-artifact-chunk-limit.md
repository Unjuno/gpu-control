# ADR 0435: Generate the cross-runtime artifact chunk limit

The maximum byte range returned by MCP artifact tools was declared in the
Worker, while four Modal readers maintained matching Python literals. The
limit is now owned by `contracts/artifact-transfer-limit.json`; the existing
generator produces Worker and Modal Python constants, and both runtimes consume
those generated values.

The limit remains 24 KiB. Storage-object limits, checkpoint sizes, and unrelated
provider payload bounds remain separate policies. Generator checks and
architecture tests reject stale outputs or consumer-local copies.
