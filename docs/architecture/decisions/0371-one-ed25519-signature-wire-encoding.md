# ADR 0371: Give Ed25519 signature text one wire-format owner

## Status

Accepted

## Context

Gateway provider observations, signed authorizations, and candidate receipts
all carry a 64-byte Ed25519 signature as unpadded URL-safe Base64. Each boundary
had its own alphabet and length check or Base64 conversion. The implementations
were nearly identical, but differed in whether unused Base64 bits had to be
canonical. This is one wire-format contract; verification claims and error
classes are separate domain responsibilities.

## Decision

Use `gpu_control.signature_encoding` as the sole Python owner of the
Ed25519-signature byte/text conversion. It accepts exactly 64 bytes and
canonical 86-character unpadded URL-safe Base64. Consumers retain their
signature verification, trust policy, claims, and public error type, mapping
the shared codec's typed failure at their boundary.

## Consequences

- The three Gateway domains use one canonical alphabet, size and pad-bit rule.
- Noncanonical encodings that decoded to the same signature bytes are rejected.
- No cryptography dependency is introduced into the shared wire codec.
- A static architecture test prevents consumer-local Base64 signature logic.
