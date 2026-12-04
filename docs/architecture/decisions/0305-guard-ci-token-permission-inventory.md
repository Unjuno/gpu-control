# ADR 0305: guard the CI token permission inventory

## Status

Accepted

## Context

The CI configuration inventory recorded where `GITHUB_TOKEN` values and other
workflow inputs were used, including prose about write scopes. The executable
workflow-security contract compared environment names and token references,
but did not compare the explicit GitHub Actions `permissions` mappings with
the inventory. A workflow could therefore gain a token permission while the
operator-facing security inventory stayed stale.

## Decision

Treat each GitHub Actions workflow's YAML permission map as the authority.
Record every explicit workflow-level and job-level permission entry in the
configuration ownership document, and make the workflow-security test compare
that table with the parsed workflow files. A newly introduced permission or
scope must update the inventory in the same change. The parser rejects
permission mappings at unsupported nesting paths rather than silently
omitting them.

The table is a checked projection, not a second source of authority. It
describes repository declarations; it does not prove the effective grants
imposed by organization/repository policy or runtime token behavior.

## Consequences

- Reviewers can see the exact read/write scope beside the job that receives it.
- Permission changes cannot silently drift from the security inventory.
- No workflow permission, secret, credential, provider setting, or runtime
  behavior changes as part of the guard.
- Hosted policy restrictions and actual runtime tokens still require separate
  live evidence.
