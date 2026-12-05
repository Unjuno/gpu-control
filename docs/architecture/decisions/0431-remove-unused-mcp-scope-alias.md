# ADR 0431: Remove the unused MCP scope alias

`mcp_oauth.js` exported `parseMcpScopes` as a four-line forwarding wrapper
around its private `parseScopes` implementation. Repository-wide reference
search found no consumer, while the actual authorization and token-validation
paths already use the private implementation directly.

Remove the orphaned export rather than retain a second name for the same
contract. Keep the private scope parser and its OAuth validation behavior
unchanged.
