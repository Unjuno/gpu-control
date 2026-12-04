# ADR 0217: Link multiple GitHub App installations to one owner identity

Status: accepted

## Context

ADR 0216 makes an `all` installation expose current and future repositories
covered by that installation, while keeping every source read scoped to one
repository. A GitHub App installation is attached to one personal account or
organization, however. A user who owns repositories across a personal account
and multiple organizations cannot access all of them through one installation.
The previous D1 model also stored the user's OAuth token on the one installation
row, incorrectly coupling the user's identity credential to an account scope.

## Decision

Keep one immutable GitHub user subject and one encrypted OAuth token pair per
Sites owner in `github_owner_identities`. Store each authorized GitHub App
installation separately, keyed by `(owner_id, installation_id)`. One Sites
owner may connect their personal account and multiple organizations, up to the
explicit installation and repository listing bounds. For every listing or
source read, combine only repositories currently covered by a connected
installation and currently accessible to that linked GitHub user. An `all`
installation covers its account's current and future repositories; `selected`
installations remain limited to the verified selection. A source read mints a
short-lived installation token for exactly one repository. Disconnect removes
all installation bindings and clears the owner's encrypted OAuth tokens while
retaining the immutable subject binding.

Use an append-only migration to move encrypted user credentials onto the owner
identity and rebuild the installation table without dropping existing
installations. The migration must preserve encrypted bytes and the selected
repository snapshot. If the combined list exceeds the explicit bound, fail
closed with a clear limit error rather than silently omitting repositories.

## Consequences

- A user can connect the GitHub App once for each personal/organization account
  whose repositories they want GPU Control to read; they can choose **All
  repositories** separately for each installation.
- Current user access and installation scope are intersected at read time, so
  revocation takes effect without trusting stale connection-time state.
- OAuth identity refresh no longer depends on which installation was most
  recently connected; cross-owner subject and installation checks remain.
- Broad repository read access still does not register arbitrary workloads,
  authorize code execution, provider selection, compute admission, or spending.
- The source migration does not update the deployed Site. Existing deployments
  need migration 0050 and the corresponding Worker release before this behavior
  is available.
