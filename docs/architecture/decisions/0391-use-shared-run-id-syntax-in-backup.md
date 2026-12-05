# ADR 0391: Use the shared run-ID syntax in backup verification

## Status

Accepted

## Context

Gateway backup verification compiled its own 32-character lowercase-hex run-ID
pattern, while Gateway contracts and related code use the reusable
`gpu_control.hex` syntax authority. A change to the identifier grammar could
otherwise make backup capture and the control plane disagree.

## Decision

Use `gpu_control.hex.LOWERCASE_HEX_32_PATTERN` for both live and archived
backup-manifest identity checks. The existing full-match validation and
user-facing error remain unchanged. The artifact-backup tests enforce that the
shared pattern is used and exercise uppercase, wrong-length, and non-hex
rejection.

## Consequences

- Backup verification and the core control plane share one run-ID grammar.
- Valid persisted IDs and backup formats are unchanged.
- The test is source-level evidence; it does not by itself establish a live
  backup/restore drill.
