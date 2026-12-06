# ADR 0287: RunPod account-inventory evidence TTL owner

**Status:** Accepted for the source candidate

## Context

Account-occupancy and Pod-inventory evidence both come from a complete
account-wide List Pods observation. Their builders independently enforced the
same integer-only 1–60 second lifetime, and their evidence validators repeated
the same 60-second maximum. RunPod catalog pricing evidence has a different
300-second lifetime and belongs to a separate trust contract.

## Decision

`runpod_inventory_evidence.py` owns the 60-second maximum and scalar TTL
validation for occupancy and reconciliation inventory evidence. The builder
passes an explicit evidence kind so existing error text remains unchanged.
Both evidence validators use the shared maximum. Pricing-evidence TTL policy
remains separate.

## Consequences

The two inventory paths cannot silently diverge on accepted TTL types or
maximum age. Evidence-specific validation, fingerprints, payload bounds, and
pricing validity remain with their respective contracts.
