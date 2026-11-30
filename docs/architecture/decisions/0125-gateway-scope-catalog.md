# ADR 0125: Give Gateway OAuth scopes one Python owner

- **Status:** Accepted
- **Date:** 2026-12-01
- **Context:** Gateway OAuth scopes were repeated in OIDC discovery, the
  password-backed OAuth server, MCP tool metadata, HTTP consent labels, Sites
  delegation principals, and service/API authorization checks. Their values
  and descriptions could drift independently.
- **Decision:** `gpu_gateway.scopes` owns the Gateway `read`, `run`, and
  `cancel` identifiers, the local OAuth `offline_access` extension, both
  supported scope sets, and their consent descriptions. All Gateway auth,
  protocol, service, experiment API, and delegation code imports those values.
  A structural test rejects reintroducing these literal identifiers elsewhere
  in the Gateway package.
- **Compatibility:** OIDC scopes, DCR allowlist, consent text, MCP tool
  security metadata, permission checks and Sites delegation grants preserve
  their current behavior. The Sites Worker external MCP permission
  `experiments:execute` is a distinct persisted contract and was not renamed or
  merged into the Python Gateway's `experiments:run` scope.
