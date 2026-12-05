# ADR 0362: Use the strict JSON owner for Gateway OIDC responses

## Status

Accepted

## Context

Gateway's bounded OIDC token and JWKS response reader already enforced unique
keys and finite numbers, but reimplemented both rules locally. It also decoded
UTF-8 and checked the top-level object shape in that module, duplicating the
shared `gpu_control.json_object` contract.

## Decision

Keep HTTP content-encoding, content-length, streaming byte limits, and
provider-specific public error mapping in `external_oidc.py`. Pass the bounded
bytes to `load_json_object` for UTF-8, syntax, duplicate-key, finite-number, and
object-shape enforcement. Include `external_oidc.py` in the architecture
consumer inventory.

## Consequences

- The Gateway no longer carries a second strict JSON syntax implementation.
- Oversize responses still stop reading at the same ceiling, and callers still
  receive their existing sanitized OIDC failure behavior.
- JWT, issuer, audience, and key validation remain owned by the OIDC module.
