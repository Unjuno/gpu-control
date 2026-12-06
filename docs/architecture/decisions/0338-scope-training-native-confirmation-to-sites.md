# ADR 0338: Scope native training confirmation to the Sites transport

- **Status:** Accepted
- **Date:** 2026-12-05
- **Scope:** owner-bound MAP-44M and owner-selected GitHub training submission

## Context

The MCP server accepts both ChatGPT Sites identity-header calls and generic
public OAuth clients. Both resolve to the same owner identity, but generic MCP
clients are public clients and do not prove that a human saw or accepted their
native destructive-write confirmation UI. Treating every `training_submit`
call as that confirmation would let an OAuth client create the exact-plan
authorization without the product's intended human approval surface.

The provider reservation, exact plan checks, one-use authorization, and owner
binding limit the run. They do not establish that the human approved it.

## Decision

Only `auth_method=chatgpt_sites` may use the host's native write confirmation
for the supported MAP-44M and owner-selected GitHub training plan kinds. A
generic MCP OAuth caller receives `TRAINING_AUTHORIZATION_REQUIRED` plus the
plan-specific same-origin `authorization_url`; it cannot create the native
authorization record or dispatch until the owner confirms that exact plan on
the GPU Control Site. No second conversational confirmation is required after
that Site confirmation.

The persisted `chatgpt_mcp_write_confirmation` value remains unchanged because
it is part of the append-only D1 migration contract. Issuance is now scoped at
the Sites transport boundary; the schema value is not treated as evidence that
all MCP clients have equivalent confirmation UI.

## Consequences

- ChatGPT Sites keeps its single native confirmation flow.
- Generic OAuth MCP clients remain usable but must hand the owner the exact-plan
  confirmation URL before provider submission.
- Owner identity, exact-plan checks, budget reservation, short expiry, and
  one-use dispatch claims remain required.
- Tests must prove generic OAuth submission creates no authorization row and
  makes no provider call until the owner completes the Site confirmation.
- This is source-only until the exact reviewed commit is released and the
  live ChatGPT path is revalidated.
