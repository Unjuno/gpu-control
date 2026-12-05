# ADR 0428: Isolate Worker artifact architecture checks

The composite Worker architecture checker enforced that R2 access is owned by
`run_artifacts.js` and that artifact transfer limits come from
`artifact_transfer_policy.js`. These checks protect a cohesive storage and
transfer boundary but were mixed into unrelated authentication, provider, and
module-graph rules.

Move those assertions into `worker-artifact-architecture-check.mjs` and keep
them invoked by the existing architecture-check command. The checks and runtime
behavior remain unchanged; the extraction creates a focused maintenance owner
for artifact storage and transfer boundaries.
