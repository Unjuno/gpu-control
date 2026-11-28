# ADR 0015: Keep provider credentials behind one Sites owner

- **Status:** accepted in merged PR #70 and deployed to Sites v95. Live
  capabilities report one configured owner and authorize the connected owner;
  anonymous MCP access returned HTTP 401. A second signed-in ChatGPT identity
  denial and live revocation are not yet verified.
- **Date:** 2026-11-29
- **Scope:** the shared Sites MCP control plane and every provider credential
  and budget configured on that deployment.

## Context

Provider credentials and spending limits are configured on the control-plane
deployment, not independently for each Sites/OAuth user. Allowing two caller
identities would therefore let both spend the same account credentials and
budget. Per-owner D1 rows do not isolate provider billing or secrets.

The product requirement is one operator using the deployment from ChatGPT and
any additional MCP clients linked to that same operator. Public Site visibility
may expose the status page, but it must not grant a second identity access to
MCP operations.

## Decision

1. `GPU_CONTROL_ALLOWED_USER_IDS` must resolve to exactly one distinct nonempty
   identity. Zero identities or more than one distinct identity closes the MCP
   owner gate for both ChatGPT Sites identity and OAuth bearer clients.
2. Multiple MCP clients may still authenticate as the same owner and share the
   same owner-bound plans, runs, artifacts, provider budgets, and credentials.
3. Keep D1 ownership predicates and historical rows intact. They protect the
   data boundary and preserve compatibility; they do not make a shared provider
   credential safe for multi-owner access.
4. Do not advertise public Site visibility as authorization. Anonymous visitors
   and any identity other than the configured owner must not reach stateful MCP
   tools or provider operations.
5. Do not treat this rule as proof that the Sites identity header is
   unforgeable at the live edge. Header provenance remains a separate release
   security check; bearer OAuth remains independently validated and
   owner-bound.

## Consequences

- A mistaken second ID fails closed instead of silently granting shared
  provider spending authority.
- Adding a second actual operator requires a deliberate architecture change to
  per-owner provider credentials, budgets, quotas, and secret references. It
  cannot be enabled by editing the allowlist alone.
- The legacy plural environment binding remains for deployment compatibility,
  but the runtime contract is single-owner.

## Revisit when

- Each owner has isolated provider credentials and independently enforced
  budgets; or
- the Sites platform identity-header contract changes and requires a different
  trusted principal resolver.
