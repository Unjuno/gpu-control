# ADR 0037: Give the baked MAP image source identity one parser

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-30
- **Scope:** MAP training app's immutable image source revision.

## Context

The MAP Dockerfile bakes `MAP_IMAGE_SOURCE_SHA` from the immutable image build
argument. At execution, `map_training_app.py` compared that value directly to
the source SHA in its validated training profile. The comparison correctly
rejected a mismatched image, but it left one MAP runtime environment read
outside `map_training_configuration.py` and outside the AST ownership map.

## Decision

- Keep the image-baked revision distinct from deployment-time Modal settings:
  it identifies the code used to build the immutable workload image.
- `map_training_configuration.py` owns parsing and canonical lowercase
  40-character SHA validation for `MAP_IMAGE_SOURCE_SHA`.
- `map_training_app.py` compares that validated value with the immutable
  source revision from its normalized training profile.
- `test_configuration_ownership.py` declares this key in the shared AST owner
  registry and rejects additional direct readers.

## Consequences

- All MAP image and profile source identities meet at one explicit validation
  boundary before the training function runs.
- Build-time provenance remains distinct from provider deployment settings and
  is not forwarded into a user-controlled process.
- Missing or malformed image provenance still fails closed as a training
  image revision mismatch.

## Validation

The MAP backend tests cover canonical, missing, malformed, and noncanonical
image source values. The Modal configuration ownership test verifies its sole
runtime reader. These checks do not deploy or invoke the MAP workload.
