# ADR 0230: Separate GitHub App connection lifecycle from repository source access

## Status

Accepted in source candidate `19453a42`.

## Context

`github_app_connection.js` owned two related but different lifecycles: linking
and unlinking a GitHub App installation to a Sites owner, and authorizing each
repository read against the current linked GitHub user and installation. The
second responsibility also refreshed encrypted user tokens, checked live
repository access, intersected it with all-or-selected installation scope,
and minted a temporary token restricted to one repository. Keeping both in the
connection module made changes to OAuth setup and source authorization share
one broad implementation surface.

## Decision

Keep App setup, OAuth completion, installation records, connection status and
disconnect in `github_app_connection.js`. Move stored user-token refresh and
identity revalidation, the live installation/user access intersection,
bounded repository listing, and exact-repository source-token minting into
`github_app_repository_access.js`.

`github_app_repository_access.js` consumes the connection module's owner-bound
installation view and configuration checks. The dependency is one-way: the
connection module does not call repository source-access code. MCP dispatch
and GitHub tools import the source-access operations directly from their
owner. No forwarding exports or duplicated authorization logic remain.

The separation does not broaden GitHub authority. A source read still requires
the linked user's current access and a matching all-or-selected App
installation; the minted installation token remains Contents/Metadata
read-only and restricted to the exact requested repository.

## Consequences

- The connection lifecycle module falls from 370 to 232 lines; its removed
  source-authorization responsibility is contained in a 143-line module with
  direct call sites and an architecture guard.
- Public MCP tool names, payloads, D1 schema, OAuth flow and token scopes do
  not change.
- Existing all-repository and selected-repository integration tests now
  import source-access operations from their owning module.
- The Worker graph gains one reachable module; the static graph check guards
  acyclicity, call-site ownership and the absence of source-access functions in
  the connection lifecycle.

## Verification

At source candidate `19453a42`, Sites `npm test` passes 319 Worker tests and
16 architecture/script tests; `npm run validate` and `npm run build` pass. The
Worker graph is acyclic with 107 reachable modules and 402 static imports.
No migration, credential, provider setting, deployment, or live GitHub grant
changed.
