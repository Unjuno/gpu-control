# ADR 0370: Use shared hex syntax in Project Control

## Status

Accepted

## Context

`project_control.runner` used local lowercase-hex patterns for Git commit SHAs
and image digests. `gpu_control.hex` already owns these canonical forms for the
Python control plane, but the architecture ownership guard previously scanned
only the core and Gateway trees.

## Decision

Use `LOWERCASE_HEX_40_PATTERN` and `LOWERCASE_SHA256_PATTERN` from
`gpu_control.hex` in the Project Control runner. Include Project Control runtime
sources in the core hex-ownership regression check.

## Consequences

- Commit and image digest syntax is defined once across core, Gateway and
  Project Control.
- Accepted values remain exactly 40 lowercase hex characters or
  `sha256:` plus 64 lowercase hex characters.
- Invalid-input rejection remains at the Project Control boundary.
