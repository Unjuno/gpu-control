# ADR 0339: Surface plan authorization by MCP transport

## Status

Accepted

## Context

Training plans have two supported confirmation paths. The ChatGPT Sites MCP
transport presents a native destructive-action confirmation when the owner
submits an exact plan. Generic MCP OAuth clients do not provide that host
confirmation; they must confirm the same owner-bound plan on the GPU Control
Site before any provider dispatch.

The submit boundary already rejects generic OAuth calls without that Site
authorization and returns an exact-plan URL. Waiting until submit to reveal
the URL makes `training_prepare` appear ready and causes an avoidable blocked
tool call.

## Decision

Use the authenticated principal's server-derived `auth_method` when projecting
`training_prepare` and `training_status`:

- Only `chatgpt_sites` plans covered by the native flow may advertise
  `training_submit` before a persisted Site authorization exists.
- Generic OAuth receives the exact-plan `authorization_url` as soon as the
  saved plan is ready for authorization. Until authorization is persisted,
  `training_submit` is omitted from `next_allowed_actions`.
- After the owner confirms the URL, refreshing the same run reports
  authorization as complete and permits submit. The plan identity, D1 record,
  and one-use dispatch authorization do not change.
- Unknown transport methods fail closed as generic clients.

The value is carried from the authenticated principal through the training
tool boundary. It is not a caller-supplied tool argument. The existing
ChatGPT Sites native confirmation remains a single confirmation, and no new
lifecycle tool or persistence field is introduced.

## Consequences

Generic MCP agents can present the next required action immediately and avoid
a failed submit attempt. The same exact-plan owner confirmation, budget
reservation, idempotency, and provider-dispatch gates remain authoritative.
The Site identity-header provenance caveat tracked by A324 remains unresolved;
this decision does not claim that the `chatgpt_sites` transport identity is
unforgeable at the hosting boundary.

## Verification

The focused integration test covers generic OAuth prepare/status withholding
submit, the exact authorization URL, and the same-run status after owner
confirmation. The ChatGPT Sites path continues to advertise native submit
without the browser authorization URL. Full Sites CI and independent review
are required before release.
