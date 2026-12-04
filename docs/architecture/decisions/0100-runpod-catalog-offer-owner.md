# ADR 0100: give RunPod catalog offer parsing one owner

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The catalog-pricing and current-pricing lanes independently selected one GPU
row and checked the workload profile, VRAM, cloud offer, positive price,
one-GPU capacity, and datacenter response shape. Their availability evidence
is intentionally different: one records GPU-wide HIGH plus any HIGH data
center, while the current lane binds HIGH stock at the exact Network Volume
data center.

## Decision

`runpod_catalog_offer.py` owns normalized offer selection and shared catalog
field validation. Both pricing lanes consume its typed result. Each lane keeps
its own availability policy and evidence schema, including exact datacenter
matching in current pricing. Existing pricing API entry points remain
unchanged, and a package-boundary check prevents either lane from restoring a
parallel catalog parser.

## Consequences

- Profile and provider catalog field interpretation have one implementation.
- GPU-wide and exact-datacenter stock evidence remain separate contracts.
- Versioned transport and pricing evidence formats remain unchanged.
- Tests guard both shared-normalizer use and the caller-specific policy paths.
