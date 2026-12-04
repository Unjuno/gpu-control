# 0083. Give owner-selected Sandbox handles one validator

- **Status:** Accepted
- **Date:** 2026-11-30
- **Scope:** Modal owner-selected training Sandbox handles

## Context

`custom_training_backend.py` and `custom_training_lifecycle.py` each validated
the same deterministic `custom-training-<32 lowercase hex>` handle. The
lifecycle module also repeated the expression inline when accepting a newly
created backend handle. The same run identity could therefore be interpreted
by separate validators at create, observation, recovery, and persistence
boundaries.

## Decision

`custom_training_handles.py` owns the handle syntax and stable
`invalid_sandbox_handle` error. Both backend and lifecycle call
`require_custom_training_handle`; their local validators are removed. The
separately named `custom-training-stage-*` resource is not the same handle
type and keeps its own contract.

## Compatibility and validation

The accepted format and error are unchanged. This is an internal source
boundary: persisted identities, Modal calls, and MCP result shapes do not
change. Focused tests cover accepted/rejected shapes and guard both callers
against adding another local parser. Gateway CI and the main CI workflow run
the same contract module.
