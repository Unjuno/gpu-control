# ADR 0382: One provider-runtime owner for lowercase hexadecimal syntax

**Status:** Accepted for the source candidate
**Date:** 2026-12-05

## Context

Gateway and Modal provider-runtime modules repeated exact lowercase
hexadecimal validation for run IDs, fingerprints, authorization evidence,
capabilities, and SHA-256 digests. Some occurrences embedded the same digit
grammar inside a domain-prefix expression. The Git commit validator also
carried an independent 40-character expression.

## Decision

`provider_runtime/lowercase_hex.py` owns exact lowercase ASCII hexadecimal
syntax and the canonical SHA-256 representation. Callers provide the required
length and retain domain meaning, surrounding prefixes, semantic checks, and
error behavior. `provider_runtime.git_commit.py` remains the semantic owner
of a full Git SHA-1 commit identifier and delegates its character grammar to
the shared helper.

Generated cross-runtime artifact schema patterns remain generated contract
data. The independently packaged Hugging Face ZeroGPU workload retains its
self-contained validator. Explicit Modal image source lists include the helper
where they package modules that now import it.

## Consequences

- Gateway and Modal provider-runtime consumers use one lowercase ASCII hex
  predicate from the package already copied into both runtime images.
- Length and identifier purpose remain explicit at the call site.
- Existing provider payloads, stored records, and public interfaces are
  unchanged.
- A source candidate does not prove that a configured immutable custom GPU
  runtime image contains a newly added Python module; that image remains a
  separate release boundary and must be covered by release packaging evidence.
- Modal unit and packaging tests guard syntax ownership and explicit image
  source inclusion. Gateway compatibility tests verify that its image copy of
  the provider-runtime package includes the helper. This decision does not
  claim deployment or live execution.
