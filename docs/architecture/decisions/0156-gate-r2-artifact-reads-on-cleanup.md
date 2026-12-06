# ADR 0156: Gate R2 artifact reads on successful cleanup

Status: accepted

Context: the local result and list paths shared `successfulRunOutputAvailable`,
but the direct R2 artifact reader independently checked only `state=succeeded`
and artifact metadata. A persisted row with an artifact reference and
`cleanup_state=pending` could therefore return artifact bytes even though the
normal status/result contract withheld them.

Decision: artifact reads use the same successful-run readiness predicate as
status and list. The owner-scoped query includes `cleanup_state`; R2 is not read
unless the run is succeeded and cleanup is confirmed. The common predicate
remains the single authority for this availability decision.

Consequences: this adds a regression check preventing R2 access for a
cleanup-pending successful row, while preserving owner checks, immutable object
metadata validation, and full-content SHA-256 verification. No data is deleted
and no provider is contacted. Existing rows with missing cleanup evidence fail
closed until their lifecycle state is reconciled.
