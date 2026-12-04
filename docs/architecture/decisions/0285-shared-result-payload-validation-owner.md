# ADR 0285: Shared result-payload validation owner

**Status:** Accepted for the source candidate

## Context

`ResultManifest.validate_shape` and `ProviderResultCapture.validate_shape`
duplicated the same bounded-result policy: retained log bounds, artifact
collection shape and count, each artifact contract, unique names, and the total
size of collected artifacts. The copies used different error wording because
they validate different persisted contracts.

## Decision

`results.py` owns `validate_result_payload`. Both manifest validation and
provider-result capture validation call it with an explicit context so their
existing error messages remain stable. The capture JSON decoder keeps its
early raw-array length check before constructing artifact objects; this is a
resource bound at the input boundary, not a duplicate semantic validation.

An architecture test requires both consumers to use the shared function and
rejects a second artifact-uniqueness or aggregate-size implementation in
provider finalization.

## Consequences

Changes to artifact-count, uniqueness, aggregate-size, and retained-log policy
now have one semantic implementation. JSON schemas, exact context-specific
errors, and the capture input-size/early-count safeguards remain unchanged.
