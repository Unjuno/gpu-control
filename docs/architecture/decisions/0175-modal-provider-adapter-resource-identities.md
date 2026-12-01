# ADR 0175: Centralize Modal Provider Adapter resource identities

**Status:** Accepted; source implemented
**Date:** 2026-12-01

## Context

The Provider Adapter's persistent Modal Volume, Dict, and Secret names were
inline in the declaration module. The owner-training `provider_resource_id` was
owned by the plan validator, while the adapter derived its App name from that
value. This made stable infrastructure identity harder to review independently
from execution code and allowed additional runtime copies to appear unnoticed.

## Decision

Make `modal_resource_identity.py` the sole runtime owner of the existing
owner-training provider resource ID, its derived App name, and the Provider
Adapter's Volume, Dict, and Secret names. Keep declarations in
`provider_adapter.py`; import identities from the owner module. Preserve the
existing import from `custom_training_plan.py` by importing the canonical
provider resource ID there. Add source contracts that prevent these resource
name literals from appearing in other Modal runtime modules and verify that
each declaration uses its assigned canonical name.

## Consequences

- Existing Modal app/resource identifiers and create-versus-lookup behavior do
  not change.
- Source ownership is easier to audit and prevents silent name drift or
  cross-wiring one resource name to another declaration.
- Hosted resource existence, contents, and secret values remain unverified.
- The new module is included in the existing Modal source directory packaged
  into the adapter image; the packaging contract covers adapter source.
