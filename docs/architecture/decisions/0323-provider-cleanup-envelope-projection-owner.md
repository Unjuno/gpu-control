# ADR 0323: Give provider cleanup envelope projection one owner

## Status

Accepted

## Context

The delegated status path, delegated run list, and adapter observation store
each independently searched provider responses for cleanup state in the same
three envelope locations and interpreted the legacy `cleanup_confirmed` flag.
Two paths validated the resulting value against the generated lifecycle
vocabulary, while the store's ordering path treated an unknown string as the
lowest-ranked state. That duplication allowed run list, status, and monotonic
observation merge to disagree about one piece of provider evidence.

## Decision

`run_output_policy.js` owns extraction and validation of cleanup state from a
provider adapter envelope. It checks the supported machine-state and result
locations, accepts only generated public cleanup states, maps unknown or
malformed values to `unknown`, and retains the exact legacy boolean fallback.
The experiment list may supply its already-decoded historical result as a
fallback. The pre-submit-cancel inference remains in the list because it is
local plan evidence, not provider cleanup evidence. Retired Colab history and
owner-training cleanup keep their distinct compatibility contracts.

The Worker architecture guard requires all three provider-envelope consumers
to use this projection owner and rejects inline parsing of those fields.

## Consequences

- Status, list, and observation ordering interpret provider cleanup evidence
  consistently.
- Invalid provider cleanup strings fail closed to `unknown` before they can
  unlock result availability or affect monotonic state precedence.
- Local cancellation and historical-provider rules remain separate.
- No schema, persistence format, provider API, or public envelope changed.
