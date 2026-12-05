# ADR 0464: Guide agents through experiment-list pagination

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway experiment MCP maintainers

## Context

The `experiment_list` response included `next_cursor` but returned an empty
`next_allowed_actions` list even when more pages existed. A filtered page can
also contain no verified matches while still having a cursor for later pages.
The tool description named cursors without telling the agent how to continue.

## Decision

When a next cursor exists, return `experiment_list` as the next allowed action
and describe that the same filters must be sent with the returned cursor. If a
page has no matching rows but more raw rows remain, explain that the cursor can
continue the search. Preserve cursor values, filters, and the response schema.

## Consequences

- Agents have an explicit continuation path instead of treating an empty page
  as the end of the search.
- The output envelope and tool name remain unchanged.
- Tests guard both the cursor/action relationship and the discovery text.
