# 0082. Give Gateway signed authorizations one cryptographic codec

- **Status:** Accepted
- **Date:** 2026-11-30
- **Scope:** Legacy Gateway's paid-execution and provider-credit authorization
  verifiers

## Context

The paid and credit authorization bridges have different issuers, audiences,
claims, cost evidence, revocation policies, and worker-admission status. Both
also carried the same flat scalar JSON bounds, canonical byte encoding,
Ed25519 PEM loading, URL-safe signature parsing, and signature verification.
Duplicating this boundary allowed the two verifiers to drift in how they
interpret signed bytes or reject malformed signatures.

## Decision

`gateway/gpu_gateway/signed_authorization.py` owns the common bounded
authorization-envelope encoding and Ed25519 verification contract. The paid
and credit bridge modules call it and translate its failures into their
existing public exception classes.

Each bridge continues to own its exact envelope fields, key-ID namespace,
issuer/audience/version checks, plan and provider binding, monetary rules,
revocation lookup, and result type. Paid approval and credit-backed execution
remain separate decisions; account credits do not become consent, and sharing
the signature codec does not wire either bridge into new admission behavior.

## Compatibility and validation

The canonical representation remains the existing ASCII-escaped,
code-point-key-sorted JSON encoding. Flat-scalar limits, 16 KiB message bound,
Ed25519 key requirement, URL-safe Base64 signature shape, signature bytes,
and domain-specific public error classes remain unchanged. Existing paid and
credit bridge tests protect the signed envelope contracts; focused tests cover
the shared codec. The Gateway implementation graph must remain acyclic.
