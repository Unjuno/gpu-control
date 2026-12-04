# ADR 0228: Describe GitHub installation coverage in capabilities

- **Status:** Accepted
- **Date:** 2026-12-03
- **Context:** The owner-training capability reported
  `authenticated_owner_selected_github_repositories`, even though the GitHub
  App contract accepts both **All repositories** and **Only select
  repositories** installations. That machine-readable value contradicted the
  setup guide and MCP tool descriptions for users choosing all-repository
  access.

## Decision

- Describe the capability as
  `authenticated_owner_github_app_installation_coverage`.
- Keep the actual current installation scope in GitHub connection state; the
  capability reports the access mechanism, not which installation mode the
  owner has granted.
- Preserve the linked-user access intersection and exact-repository read-token
  boundary. Installation-wide read access does not register a source or
  authorize compute.

## Consequences

- Client-neutral capability output no longer incorrectly implies that only
  individually selected repositories are supported.
- The setup and connection tools remain responsible for explaining the
  all-repository and selected-repository choices.
- No authorization scope, installation, or runtime permission changes.
