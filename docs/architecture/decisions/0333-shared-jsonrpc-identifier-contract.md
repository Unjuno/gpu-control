# ADR 0333: Share the JSON-RPC identifier contract across runtimes

- **Status:** accepted and implemented in source.
- **Date:** 2026-12-04
- **Scope:** the Sites MCP protocol boundary and legacy Gateway protocol.

## Context

Gateway normalized IDs to strings or integers, while Sites passed parsed IDs
through unchanged. This allowed invalid arrays, objects, booleans, fractional
numbers, or unsafe numeric values to reach Sites responses and left the two
runtimes with different identity semantics. JavaScript also cannot preserve
integers outside the IEEE-754 safe range exactly.

## Decision

- Accept string IDs, including the empty string, and finite integral numeric
  values in the inclusive safe-integer range `[-9007199254740991,
  9007199254740991]`.
- Normalize an integral floating-point representation such as `1.0` to the
  integer value `1`. This reflects JSON's single number type and gives Python
  and JavaScript parsers the same semantic contract.
- Reject booleans, null, fractional/non-finite numbers, unsafe integers,
  arrays, and objects. For an authenticated request, an invalid ID receives
  JSON-RPC `-32600` with a null response ID before protocol-header errors or
  tool dispatch. The Sites endpoint returns HTTP 400.
- Transport authentication remains the first boundary. On an unauthenticated
  Gateway tool call, the existing JSON-RPC linking challenge takes precedence;
  Sites returns its HTTP authentication challenge before reading the body.
  Neither path dispatches the tool. This preserves the client sign-in flow.
- Keep one runtime implementation in each language and test both against
  `contracts/jsonrpc-identifier-cases.json`; the fixture is the shared
  cross-runtime authority. Protocol-specific response/status handling remains
  local to each runtime.

## Consequences

- Sites and Gateway make the same accept/reject decision for the shared ID
  cases, and large numeric IDs cannot be silently rounded by JavaScript.
- For authenticated requests, an invalid Gateway ID now takes precedence over
  modern-version header diagnostics, matching the Sites protocol parser.
- Previously accepted unsafe integer IDs are now rejected. Safe integral
  numeric spellings that decode as `1.0` are normalized to `1` in Gateway,
  matching Sites behavior. String IDs remain the lossless option.
- No tool arguments, provider execution, authorization scopes, or stored run
  identifiers change.

## Revisit when

- A supported JSON-RPC client contract requires a broader numeric domain; or
- both runtimes adopt a lossless JSON number representation with matching
  response serialization.
