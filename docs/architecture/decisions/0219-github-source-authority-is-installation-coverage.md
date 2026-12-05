# ADR 0219: Define GitHub source authority by installation coverage

Status: accepted

## Context

The owner-selected training policy described a repository as individually
"selected in" a GitHub App installation. That wording no longer matched the
source connection contract: an owner can install the read-only App on **All
repositories** for a personal account or organization, and the Worker then
lists every current repository covered by that installation and currently
accessible to the linked GitHub user. The older wording could be read as
requiring a per-repository allowlist before a private repository was usable.

## Decision

Define source authority as the intersection of:

1. a repository covered by one of the owner's connected GitHub App
   installations; and
2. a repository currently accessible to that installation's linked GitHub
   user.

An **All repositories** installation makes all current and future repositories
in that personal account or organization available without selecting them one
by one. A selected-repository installation remains narrower. This installation
coverage only authorizes bounded source reads: each source read still uses a
short-lived token scoped to that exact repository. It does not register a
source, authorize execution, select a provider, or permit spending.

## Consequences

- Agent and repository policies describe installation coverage and current
  linked-user access as separate conditions.
- Users can connect one personal account and each relevant organization, then
  choose **All repositories** for broad read availability.
- No GitHub write permission or repository-publication change is implied.
- Runtime behavior is unchanged. The multiple-installation implementation
  requires migration 0050 and a Site release before it is available in
  ChatGPT.
