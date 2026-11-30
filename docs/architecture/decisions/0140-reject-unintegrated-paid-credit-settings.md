# ADR 0140: reject unintegrated PAID/CREDIT Gateway settings

## Status

Implemented at source `2d7d09c4`; exact-head CI passes. PR #72 remains open
and unmerged.

## Context

Gateway contained six environment settings and corresponding `Settings`
fields/properties for PAID and provider-credit trust maps, issuer IDs, and
policy versions. They were validated during startup but no production route,
Worker, provider registration, or admission path consumed them. The paid and
credit verifiers accept injected trust maps as pure utilities. The PAID
coordinator/storage are also not composed into production. The P5
specification already states that these verifiers are not runtime execution
authorization.

Well-formed environment settings therefore looked active while having no
effect on whether a provider operation was permitted.

## Decision

Remove the dormant PAID/CREDIT fields, key-map properties, and validation from
`Settings`. Retain the six legacy environment names in one explicit deny list
and make `Settings.from_env()` fail with a value-free error if any is
configured. Keep the pure verifier and storage utilities, whose trusted keys
and authority context must be injected by a future integration owner. Update
the P5 specification to distinguish historical configuration from current
runtime support.

## Consequences

- Configuring a PAID/CREDIT env variable no longer allows Gateway startup to
  appear successful while authorization remains unwired.
- Gateway deployment examples continue to omit these unsupported settings.
- Pure verification utilities remain testable and do not imply a production
  execution capability.
- Wiring these authorizations into an actual provider route remains a separate
  security-sensitive product task requiring the outstanding P5 authority,
  durable worker, pre-create, revocation, and restart requirements.

## Validation

Focused configuration, key parsing, PAID, and CREDIT suites pass locally.
The full Gateway suite, package-boundary tests, compileall, and
`git diff --check` pass locally. Exact-head CI passes: Gateway
`46525403403`, Project bridge `46525403416`, and CI `46525403494`.
