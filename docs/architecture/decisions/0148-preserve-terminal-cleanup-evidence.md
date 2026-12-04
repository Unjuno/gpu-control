# ADR 0148: Preserve terminal cleanup evidence across conflicting observations

## Status

Accepted

## Context

The delegated run writer ranks lifecycle progress to reject stale responses. The
`confirmed` and `not_required` cleanup values intentionally shared a rank,
because both represent a terminal cleanup outcome. The merge path nevertheless
copied the later response's cleanup value, allowing a contradictory response to
replace the persisted value. A state advance could also carry a weaker cleanup
value and replace stronger prior evidence.

## Decision

When merging an observation, preserve the current cleanup value if the incoming
cleanup is weaker or has equal rank but a different value. Continue accepting
execution state advances and compatible result enrichment while carrying that
cleanup value forward. A stale execution state remains rejected. The shared
lifecycle-contract generator also requires the training cleanup set to be a
subset of the public cleanup set.

## Consequences

- Terminal cleanup evidence does not change because of a weaker or contradictory
  provider response.
- A newer execution state may be recorded while stronger existing cleanup
  evidence is retained.
- A later authoritative response cannot resolve an equal-rank cleanup conflict;
  the stored value remains canonical until a separately designed reconciliation
  rule exists.
- No provider calls, migrations, credentials, budgets, or deployment changed.
