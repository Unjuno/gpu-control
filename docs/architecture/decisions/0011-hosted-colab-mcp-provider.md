# ADR 0011: Integrate hosted Colab MCP as a Sites provider

- Status: superseded by ADR 0142; do not implement or reactivate
- Date: 2026-11-28
- Supersedes: ADR 0010

> **Historical proposal only.** Colab is retired from GPU Control execution.
> This ADR is retained as design history; its provider and OAuth guidance is
> no longer current.

## Context

GPU Control's product requirement is a single ChatGPT Sites conversation and
one owner-scoped run ledger across providers. Google publishes a hosted Colab
API MCP at `https://colaboratory.googleapis.com/mcp` with runtime discovery,
creation, code execution, session/runtime deletion, and subscription lookup.
It uses Google OAuth/ADC; Google's remote MCP does not support dynamic client
registration.

The official Colab CLI supports headless Linux/macOS automation, including an
ephemeral `colab run` job that tears down its runtime. Its current OAuth token
uses the operating system's native keyring; session metadata and history are
local under `~/.config/colab-cli/`, separate from Sites D1. The CLI can run in
CI only when that runner has a supported Colab identity. Embedding the CLI in
a Sites Worker is impossible because a Worker cannot launch a local process.
The repository explicitly retired its former macOS Runner, Keychain bearer,
and `/runner/*` routes; that retired Runner must not return.

## Decision

Implement the hosted Colab API MCP as a Sites provider adapter. Sites remains
the user-facing MCP and the sole authority for owner identity, source and
plan, run lifecycle, internal budgets, result metadata, and cleanup receipt.
Each Sites owner connects their Google account once using a Google OAuth web
client owned by this product. No local Runner or Keychain credential is used.

The OAuth callback must bind the Google account connection to the authenticated
Sites owner with a one-time state/PKCE flow. Refresh credentials are encrypted
at rest using a Cloudflare secret-managed data-encryption key; they are never
returned to tools, passed into the Colab runtime, or included in logs. An owner
can disconnect the Google account, which revokes the grant where supported and
removes the encrypted credential. The credential contract, encryption, and
revocation path require independent security review before enabling runs.

The Sites adapter calls Google's hosted MCP endpoint using the linked owner's
Google OAuth token. Its own tool contract maps the provider lifecycle to the
existing GPU Control plan/run records; it does not expose generic raw MCP calls
to the agent. The direct standalone Colab MCP/CLI integrations remain available
to the owner in other clients, but their runs are not counted as GPU Control
acceptance evidence. A CI job that invokes the CLI directly is likewise outside
the Sites run ledger. Do not expose CLI and hosted-MCP dispatch as two Colab
provider routes; that would fork authorization, retries, history, and cleanup.

## Required controls

1. OAuth uses minimum required scopes, exact callback allowlisting, one-time
   state, PKCE, authenticated Sites-owner binding, verified Google identity,
   CSRF protections, encrypted token storage, bounded refresh, and disconnect.
2. Google account connection is a separate principal from ChatGPT Sites and
   GitHub. A connected account does not by itself authorize experiment submit.
3. Runtime discovery is read-only. Prepare resolves one eligible runtime and
   exact immutable repository source before any runtime allocation.
4. Runtime creation uses a stable UUID requestId, persisted provider operation
   identity, and D1 state recovery. Ambiguous calls resume with the same request
   identity; no blind retry allocates another runtime.
5. Each run uses an isolated session and unique executionId. A timeout resumes
   the same execution ID. Cancellation closes only the session/runtime owned by
   that run; unrelated user notebooks/runtimes remain untouched.
6. Source and outputs are size-bounded and artifact checksums are calculated
   independently. Provider responses, code output, and artifacts remain
   untrusted.
7. Do not claim a precise dollar cap: the hosted MCP reports subscription tier
   and runtime eligibility, not documented per-run CU or monetary cost. A Sites
   reservation is an internal guard only. Require fresh quota/runtime
   eligibility and strict duration limits; fail closed when cost constraints
   require an exact quote.
8. CI is offline by default. Any future live Colab workflow is separately
   credentialed, manual/owner-controlled, quota-bounded, prohibited on ordinary
   pull requests, and not a replacement control plane.
9. Google policy restricts remote control, bypassing the notebook UI, and
   distributed workers on managed runtimes when the account is free or has no
   positive compute-unit balance. The Colab API exposes tier and runtime
   eligibility but not the balance. At the exact-plan write confirmation, the
   owner must set `positive_compute_units_attested: true` on the exact submit
   only after confirming positive units and accepting that actual consumption
   is not exposed or capped by GPU Control; recheck tier and GPU eligibility
   immediately before submit. Never treat an earlier attestation
   as reusable. A free tier without positive units is not an allowed automated
   execution route. The run plan must state that exact dollar cost is
   unknown and that GPU Control cannot buy or top up Pay-As-You-Go units.
10. Colab-managed runtime egress is unrestricted by this control plane. State
    this in the exact plan, run only immutable owner-selected code the owner
    trusts with network access, and never mount Drive, inject credentials, or
    place private data in the runtime. This lane must not claim Modal's egress
    controls.
11. Deleting a runtime destroys all data. The exact run plan and write
    confirmation must explicitly authorize deleting its newly created runtime
    after bounded outputs and checksums are collected. Never delete an
    unrelated or pre-existing user runtime/session.

## Implementation sequence

1. Add owner-bound Google OAuth connection lifecycle and encrypted credential
   storage with cross-owner, replay, refresh, and revocation tests.
2. Add a bounded hosted-MCP client with endpoint allowlisting, schema checking,
   request/response size limits, deadlines, and safe OAuth refresh.
3. Add read-only capability projection, then exact-plan preparation with
   immutable source and explicit unknown-cost semantics.
4. Implement D1-backed asynchronous runtime operation tracking, execution
   idempotency, cancellation, artifact transfer, and cleanup verification.
5. Run offline CI and independent security review. Keep admission closed.
6. After the owner connects the Google account, verify one small bounded GPU
   execution under current Colab account quota, independently validate its
   artifact digest and actual GPU, and verify run-owned runtime deletion before
   advertising the route from any MCP client.

## Consequences

- ChatGPT Agents can choose Colab through the same Sites MCP and run ledger.
- Sites must protect long-lived Google refresh credentials; compromise impact
  is constrained by minimal OAuth scopes and owner-specific records.
- Google OAuth client configuration and user consent are required once. Google's
  DCR restriction means these cannot be silently inferred from Sites or ChatGPT
  sign-in.
- Provider-side dollar spend cannot be stated as hard-bounded without a
  documented quote/quota mechanism. Product copy must disclose this clearly.
- Colab execution requires an exact-plan confirmation that also attests to
  positive compute-unit balance because the documented API cannot expose
  that balance. This adds no second conversational approval; it uses the
  existing native write confirmation. GPU Control cannot trigger a top-up.
- The owner-selected Colab runtime has open network egress. Do not offer it for
  secrets/private data, and show this provider difference before execution.
- The Google Colab CLI remains usable from a user's local agent or CI for
  independent workloads. Its sessions do not appear in GPU Control's run
  ledger. A future CI execution host must implement the same owner-bound job
  protocol rather than act as a second control plane.

## Current implementation status (2026-11-28)

The source implementation wires the owner-scoped OAuth connection and
fixed hosted MCP client into the shared provider lifecycle. It prepares
owner-selected public GitHub sources, persists a Colab operation journal,
recovers status against stable runtime/session/execution IDs, routes
cancellation and verified R2 artifacts through common MCP tools, and includes
Colab in the explicit `experiment_reconcile` MCP operation and provider
capabilities. No automatic background schedule is configured in this
repository; reconciliation advances only when an authenticated MCP client
calls it. The local lifecycle integration test covers lost runtime-create
response recovery with a fake provider. This is source evidence only:
independent security review, production OAuth/configuration and migration, and
one bounded live GPU acceptance remain incomplete. Admission is closed by
default. The exact-call positive-CU attestation is part of the submit contract;
keep admission closed until the remaining release gates pass.

## References

- [Official Colab API MCP tools and schemas](https://developers.google.com/colab/api/reference/mcp)
- [Google MCP OAuth and DCR limitations](https://docs.cloud.google.com/mcp/authenticate-mcp)
- [Colab runtime creation idempotency and quota](https://developers.google.com/colab/api/reference/rest/v1beta/runtimes/create)
- [Colab execution resumption and cancellation](https://developers.google.com/colab/api/reference/mcp/tools_list/execute_code)
- [Colab MCP subscription fields](https://developers.google.com/colab/api/reference/mcp/tools_list/get_subscription)
- [Colab usage limits and availability](https://research.google.com/colaboratory/faq.html)
- [Colab CLI for local agents and CI](https://github.com/googlecolab/google-colab-cli)
- [Sites architecture pivot and Runner retirement](../../decisions/2026-11-11-sites-d1-architecture-pivot.md)
