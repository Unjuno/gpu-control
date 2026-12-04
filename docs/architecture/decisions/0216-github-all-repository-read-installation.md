# ADR 0216: Separate all-repository read access from per-source authorization

Status: accepted

## Context

The owner-installed GitHub App is read-only, but GPU Control required its
installation to use GitHub's `selected` repository mode and saved the
connection-time repository set as a permanent allowlist. That made an
all-repository App installation unusable and prevented newly created
repositories from appearing without reconnecting. The product flow already
requires the owner to name a source repository for registration and creates a
repository-scoped installation token for each source read.

## Decision

Accept both `selected` and `all` read-only App installations and persist the
verified GitHub selection mode. In `all` mode, enumerate the intersection of
the current installation repositories and the linked GitHub user's current
accessible repositories; do not pin that discovery list to connection time.
For each source read, continue to validate that exact repository and mint a
short-lived token limited to that repository with Contents and Metadata read
permissions. Keep selected-mode installations restricted by their original
repository set. The database migration expands its selection constraint while
copying every existing binding and encrypted token unchanged.

Repository read access does not authorize code execution, provider selection,
compute admission, or spending. Workload content stays untrusted and the
existing manifest, pinned commit, plan, budget and provider gates remain in
force.

## Consequences

- Owners can connect all current and future repositories covered by their
  GitHub installation without reauthorizing each repository.
- GitHub user access is still checked on every repository listing/source-token
  request; each issued source token is restricted to one named repository.
- Existing selected-mode connections retain their narrower behavior and their
  stored identity/token state is preserved by migration 0049.
- This source change does not update the deployed Site or apply migration 0049.
