# ADR 0422: Give Sites HTML responses one owner

The Sites Worker had its shared HTML page template, escaping helper, and
security response headers in `index.js`, then injected them into OAuth and
training-authorization route factories. This made the transport composition
root own a presentation/security policy and widened route construction
contracts with helpers that all routes used identically.

`worker/html_response.js` is now the single owner of the common HTML response
shell and its fixed security headers. Route modules import that leaf directly;
they retain ownership of route-specific content and dynamic-value escaping.
The composition root no longer implements or injects HTML helpers. A focused
architecture guard fixes the permitted consumer set so the response policy
does not drift back into transport wiring.

This is an internal module-boundary change. HTTP paths, response markup,
status codes, headers, OAuth behavior, and persisted data remain unchanged.
