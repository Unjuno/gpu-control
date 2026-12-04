# ADR 0028: Give Gateway errors and OAuth schema independent owners

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** legacy Gateway Python module graph and database bootstrap.

## Context

`local_oauth.py` imported the shared `GatewayError` from `service.py` and
registered OAuth tables on `store.py`'s metadata. `migrations.py` imported
those table objects back from `local_oauth.py`; `Store.initialize` imported
`local_oauth` to register them. `provider_selection.py` imported `Store` only
for annotations. Together these edges formed the remaining Gateway runtime
import cycle and made database schema ownership depend on the authentication
use case.

## Decision

- `errors.py` owns `GatewayError` as a leaf contract. `service.py` imports the
  same class, preserving the existing `gpu_gateway.service.GatewayError`
  import path and class identity. Routes, auth, and use-case modules import the
  canonical owner.
- `oauth_schema.py` owns local OAuth table definitions on independent
  `oauth_metadata`. `local_oauth.py` imports and re-exports those exact table
  objects. Migration code and the owner-migration utility depend directly on
  the schema owner. Store bootstrap explicitly creates the OAuth metadata
  after the versioned migrations and normal run-state metadata.
- The `Store` reference in provider selection is type-only.
- The package-boundary test checks the complete explicit runtime import graph
  for `gpu_gateway` implementation modules. It excludes `__init__.py` API
  aggregation, `TYPE_CHECKING` imports, and imports performed only through
  runtime reflection; it is not a proof about dynamic loading.

## Consequences

- The Gateway's checked implementation graph has no explicit runtime cycles.
- OAuth schema definitions and Gateway error contracts each have one owner.
- Existing service exception and local OAuth table imports keep object
  identity for repository and external callers.
- OAuth DDL creation remains idempotent and versioned migrations retain
  control of additive schema transitions.

## Revisit when

- Gateway uses dynamic imports for implementation modules or makes package
  initializers implementation-bearing; or
- database metadata creation order changes in a way that affects deployed
  SQLite/PostgreSQL schemas.
