# ADR 0165: inventory CI values separately from hosted configuration

**Status:** Accepted for the source candidate

## Context

The configuration inventory covered Sites settings and declared Modal and
Cloudflare resource references, but left workflow-scoped variables and token
uses as separate unfinished work. CI fixtures, user-selected dry-run inputs,
build identities, and hosted deployment settings have different owners and
must not be mistaken for one another. The source checkout also has no tracked
Wrangler deployment manifest, so it cannot establish live D1/R2 bindings or
hosted secret values.

## Decision

Document GitHub Actions variables and built-in token scopes by workflow and
step, mark local database credentials as test fixtures, and record the
source-level resource declarations already guarded by Modal packaging tests.
Treat live resource existence and configuration as an independent read-only
platform-state question. Do not add a parallel configuration format or infer
hosted settings from the source inventory.

## Consequences

The source inventory now separates product settings, deployment resource
references, and CI-only values. Existing workflow security tests continue to
enforce narrow GitHub token use and publish permissions. Hosted resource state,
secret provisioning, and retention remain unverified until an authorized
read-only platform audit supplies current evidence.
