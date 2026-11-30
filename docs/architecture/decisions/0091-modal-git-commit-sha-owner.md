# ADR 0091: give Modal Git commit SHA syntax one owner

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

Modal control-plane modules and the packaged provider runtime each validated
full lowercase Git commit IDs with repeated copies of the same 40-hex pattern.
The MAP app also packages its source modules explicitly, so a shared validator
must be included in that image instead of relying on implicit automounting.
Two deliberate copies are different: the generated artifact-reference
contract has a cross-runtime JSON source, and the standalone ZeroGPU payload
must remain self-contained.

## Decision

`provider_runtime.git_commit.is_git_commit_sha` owns the Modal package's
lowercase, full-length Git commit syntax. Modal control modules and provider
runtime backends call it while preserving their existing domain errors and
surrounding source/plan checks. The MAP training image explicitly packages the
module alongside `map_training_configuration`.

The generated artifact-reference contract remains derived from its shared
JSON definition. The standalone ZeroGPU payload keeps its inlined validator;
its conformance remains covered at the artifact boundary rather than by an
import from the control runtime.

## Consequences

- Modal control-plane and adapter-runtime modules use one generic Git commit
  syntax validator.
- Provider-specific errors, registered-source membership, repository access,
  and checkout integrity remain owned by their existing domain modules.
- The MAP function image includes every explicit local module dependency.
- The Modal validator is checked against the shared commit-SHA boundary vectors
  also used by the Worker and Python control plane.
- Generated wire contracts and isolated provider payloads retain their
  required runtime boundaries.
