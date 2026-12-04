# ADR 0221: Authorize an explicitly named repository without enumerating all repositories

Status: accepted

## Context

An **All repositories** GitHub App installation is intended to make every
current and future repository in the connected personal account or
organization available for owner-selected source operations. The existing
source authorization path enumerated the App installation and linked user's
repository lists before every source token mint. Those discovery APIs are
bounded at 500 repositories, so an unrelated account-size limit could prevent
using a repository whose exact name the owner already supplied.

## Decision

For an explicitly named `owner/repository`, authorize the source read using
three independent checks:

1. The currently authenticated GitHub user token resolves that exact
   repository and its immutable repository ID.
2. The connected GitHub App installation belongs to the named owner. In
   **Only select repositories** mode, the repository ID must also be in the
   installation's saved selected-repository snapshot.
3. GitHub issues an installation token limited to that one repository with
   `contents: read` and `metadata: read`; the Worker validates the token's
   returned repository, immutable repository ID, and permissions before using
   it. The ID must match the ID returned by the linked user's exact-repository
   authorization check; matching `owner/name` alone is insufficient because a
   repository can be deleted and a different one created under the same name.

For **All repositories** installations, do not enumerate or persist a
repository snapshot during OAuth completion. Resolve current user access only
for the exact repository used by a source operation. Keep repository discovery
as a separate bounded listing interface; failure to return a complete list
must not block an explicitly named repository that passes the exact checks.

## Consequences

- Users can install the App on **All repositories**, including private ones,
  then name a repository directly without a per-repository registration or
  internal ID.
- The App retains read-only permissions. The token used for each source read
  remains short-lived and scoped to exactly one repository.
- Selected-repository installations remain constrained by their saved
  immutable repository IDs; renaming a selected repository does not silently
  widen access.
- A short-lived token is rejected if GitHub's response has the expected name
  but a different immutable repository ID, closing a name-reuse race between
  user authorization and token minting.
- `github_repositories` remains a bounded discovery view. It is not the source
  authorization authority for an explicitly named repository.
- This decision does not permit code execution, choose a provider, grant GitHub
  write access, or authorize compute spending.
