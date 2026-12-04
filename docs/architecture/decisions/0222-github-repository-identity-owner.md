# ADR 0222: Give GitHub repository identity syntax one owner

Status: accepted

## Context

The all-repository source path validates GitHub owner names, repository names,
full `owner/repository` identities, and user-token API paths in several modules.
The copies had drifted: one path accepted owner names with a trailing hyphen,
while another rejected valid repository names containing consecutive dots.
The source parser, token boundary, and API allowlist should agree on one
GitHub-specific identifier contract.

## Decision

- `github_repository_identity.js` owns validation and parsing for GitHub owner
  logins, repository names, full names, and the exact repository metadata API
  path.
- Source registration, user-access checks, OAuth API request fencing, App
  installation token creation, and installation response validation consume
  the shared helpers while retaining their own error semantics.
- Repository names `.` and `..` are rejected as path segments; names such as
  `model..archive` remain valid because the path is constructed from validated
  owner/name components and cannot escape the API route.
- Git ref syntax, artifact repository IDs, permissions, installation scope,
  and execution authorization remain separate concepts.
- Worker architecture checks reject known duplicate GitHub owner/name grammar
  fragments outside the identity owner.

## Consequences

- Every source and GitHub token operation applies the same GitHub identity
  rules; valid repositories with consecutive dots no longer hit a broader
  `path.includes("..")` rejection.
- The change only tightens invalid owner syntax and does not widen repository,
  installation, permission, or compute authority.
- Existing error codes and token scope remain owned by the calling operations.
