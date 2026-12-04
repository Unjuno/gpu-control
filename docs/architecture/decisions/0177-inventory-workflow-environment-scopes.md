# ADR 0177: Inventory GitHub Actions environment scopes

**Status:** Accepted; source implemented
**Date:** 2026-12-01

## Context

Configuration ownership work had identified workflow-only environment values
as an open inventory item. Workflow variables include user-provided dry-run
inputs, fixed test fixtures, local test-database settings, immutable image
identities, and GitHub's generated token. Moving one to a broader job scope can
change credential exposure even when its value is unchanged. Existing checks
covered only parts of this surface.

## Decision

Treat `.github/workflows/*.yml` as the source authority for workflow-only
environment values and scopes. Require a test to compare the complete set of
workflow files and every non-empty job, service, and step environment against
an explicit inventory of names and values. Keep generated GitHub tokens scoped
to the exact verification, report, or image-publication consumer; keep test
database values and sentinels clearly classified as non-production fixtures.
Record the source inventory separately from external GitHub repository/org
policy and actual runtime token grants.

## Consequences

- New workflows and environment moves become explicit reviewable changes.
- Token scope regressions fail in the normal Python test suite.
- The contract protects checked-in workflow source only; it cannot prove
  hosted repository settings or the effective token grants of an actual run.
- This closes the workflow-environment slice of A11, not the broader
  deployment-resource or hosted-state inventory.
