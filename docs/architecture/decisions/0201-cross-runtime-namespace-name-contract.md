# ADR 0201: Give cross-runtime namespace/name identifiers one grammar authority

Status: accepted

## Context

The same broad `namespace/name` shape appeared in Python authorization, Modal
Hugging Face resource allowlists, Sites Worker plans and MCP schemas, and the
artifact-reference contract. Hand-maintained regular expressions could drift
between these runtimes. GitHub target repository validation has a narrower
owner grammar and must remain distinct; path components and historical Colab
records also have their own semantics.

## Decision

Make `sites/gpu-control-sites/contracts/namespace-name.json` the authority for
the broad shared identifier grammar. Generate Python core, Worker, and Modal
runtime matchers from that contract. Derive the artifact-reference schema
pattern from it. Migrate only consumers that accept this same language; retain
GitHub-specific validation and unrelated path/legacy predicates in their
existing owners.

The runtime matcher and generated schema pattern require an exact whole-string
match. In particular, the Worker and client schema no longer accept a trailing
line terminator via JavaScript's `$` anchor. This is an intentional rejection
of malformed identifiers; the schema's object shape remains unchanged.

## Consequences

- One contract change regenerates the equivalent matcher in each supported
  runtime and the artifact-reference schema.
- The Worker dependency graph includes the shared generated matcher, so the
  graph/package reachability check ensures it ships.
- Runtime-specific error messages and domain checks remain local.
- GitHub target repository rules are not generalized into the broader
  namespace/name contract.
