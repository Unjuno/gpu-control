# ADR 0465: Guide Sites agents through experiment-list pagination

- Status: accepted
- Date: 2026-12-06
- Decision owners: Sites experiment MCP maintainers

## Context

The Sites `experiment_list` returned a page cursor, but its tool description
did not tell an agent to preserve filters and continue with that cursor. An
agent could stop after the first page or treat an empty page as the end even
when `page.has_more` remained true.

## Decision

Document the continuation contract on the existing `experiment_list` tool:
when `page.has_more` is true, call the same tool with `page.next_cursor` and
the same filters. Explicitly note that an empty page can still have a next
cursor. Keep the response schema and list implementation unchanged.

## Consequences

- Agents receive direct guidance for reading all pages without asking the user
  to manage internal pagination details.
- No storage, provider, authorization, or external tool behavior changes.
- Contract tests guard both continuation details in the published description.
