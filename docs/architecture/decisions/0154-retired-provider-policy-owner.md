# ADR 0154: Give retired provider compatibility one policy owner

- **Status:** accepted for the PR #81 source candidate.
- **Date:** 2026-12-01
- **Scope:** Sites Worker recognition and rejection of retired Colab calls.

## Context

Retired Colab identity was repeated in the MCP transport entrypoint, experiment
routers, and historical result/artifact projections. The four legacy tool
names were separately recognized by a prefix check. These copies represented
one compatibility policy and could drift during future provider cleanup.

## Decision

1. `retired_provider_policy.js` owns the retired Colab provider ID, workload ID,
   exact legacy tool-name set, and pure recognition predicates.
2. The external MCP boundary uses the call predicate to preserve the bounded
   `PROVIDER_RETIRED` response. Internal experiment routers retain their own
   fail-closed guards and consume the same provider predicate.
3. Historical run/result/artifact readers use the same identifiers while
   remaining owner-bound and read-only. This module does not register a route,
   add an execution capability, or contact Google.
4. The architecture guard rejects duplicate retired provider, workload, and
   tool-name literals in other reachable Worker modules.

## Consequences

The retired compatibility vocabulary has one explicit owner and one testable
call boundary. Existing persisted rows and owner-scoped historical reads stay
compatible; active provider selection and the public tool schema are
unchanged. The worker graph gains one small policy module.

## Revisit when

Historical Colab data has a verified retention/migration policy and the
compatibility readers can be removed without losing required owner history.
