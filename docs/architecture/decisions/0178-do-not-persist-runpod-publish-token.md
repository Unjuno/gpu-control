# ADR 0178: Do not persist RunPod image-publish credentials in checkout

**Status:** Accepted; source implemented
**Date:** 2026-12-01

## Context

The RunPod canary image workflow has a pull-request build job and a separate,
manual main-branch publication job. The latter uses GitHub's generated token
only for the GHCR login action, but both jobs used `actions/checkout` defaults,
which persist the checkout credential in local Git configuration.

## Decision

Set `persist-credentials: false` for the checkout step in both RunPod canary
jobs. Keep package publication authentication confined to the explicit
Docker login action. Add a workflow-security test that requires this setting in
each job.

## Consequences

- Later build steps and Docker build context cannot inherit the checkout
  credential through local Git configuration.
- The publication job still receives its explicitly scoped
  `packages: write` token at the GHCR login action.
- This is a source-level workflow boundary; no publication was triggered and
  no hosted token grant was inspected.
