# ADR 0220: Isolate unavailable GitHub installations during owner reads

Status: accepted

## Context

An owner may connect a personal GitHub account and multiple organizations.
Those installations can later be uninstalled or become permanently
unavailable. Repository discovery currently enumerates all linked
installations. Treating one definitive missing-installation response as a
failure for the whole enumeration prevents reads from otherwise healthy
installations. Treating every error as unavailable would be unsafe because a
temporary outage or authorization failure could be mistaken for an empty
repository set.

## Decision

While enumerating repositories, classify only HTTP 404 or 410 from creation of
the GitHub App's installation-scoped listing token as a definitively
unavailable installation. Skip that installation for this read and continue
with the remaining linked installations. Do not delete or rewrite the stored
installation record.

For every available installation, keep the existing authorization boundary:
the listed repository must be covered by the installation and currently
accessible to the owner's linked GitHub user. Source reads still mint a
short-lived token for exactly one repository with Contents and Metadata read
permissions.

Network errors, malformed responses, authentication/permission failures,
rate limits, server errors, and all other unexpected responses fail the whole
read closed. They must not be converted into an empty repository list or a
partial list that hides the failure.

## Consequences

- One removed organization installation no longer blocks healthy linked
  installations.
- The owner retains control over relinking or disconnecting unavailable
  installations; reads do not silently mutate account state.
- Temporary GitHub failures remain visible and cannot be mistaken for missing
  repositories.
- 404/410 isolation is tested separately from transient API failure behavior.
