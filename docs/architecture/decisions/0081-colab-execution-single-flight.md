# ADR 0081: Journal and fence Colab code execution

## Status

Historical: implemented only in the retired Colab route; current scope is
governed by [ADR 0142](0142-authoritative-colab-retirement.md).

> No active Colab execution code or setup is supported by this repository.

## Context

The Colab MCP `execute_code` tool is not generally idempotent. Its execution ID
reattaches to a pending call, but after a result has been returned, reusing that
ID can run the code again. A status request can also race another status
request. Without a durable claim, concurrent or recovered lifecycle calls can
submit duplicate code. A returned but malformed or untrusted receipt is
especially important: retrying execution after receiving it could repeat model
training or other user code.

Google documents the execution-ID behavior: repeating the same call reattaches
while execution is pending, but runs code again after that execution has
completed. Retrying an ambiguous lost response is unsafe because the service
cannot know whether remote execution is still pending or already finished:
<https://developers.google.com/colab/api/reference/mcp/tools_list/execute_code>.

## Decision

Make the owner-bound Colab operation journal the authority for the one active
`execute_code` request. Atomically claim `execution_pending` for a bounded lease
longer than the HTTP timeout. Only the caller that owns that exact lease may
persist a response; late owners are fenced. Concurrent status calls return a
stable in-progress outcome without calling Colab.

If transport fails before a provider response is received, leave the lease in
place until it expires so concurrent callers cannot race the original request.
After expiry, persist a bounded untrusted-outcome marker, advance to cleanup,
delete only the run-bound runtime, and return an uncertain terminal result.
Never retry code after an ambiguous response or an untrusted receipt.

## Consequences

- Concurrent lifecycle callers cannot issue parallel `execute_code` calls for
  one owner/run/fingerprint.
- A stale caller cannot overwrite the response after its claim expires.
- Invalid provider output becomes durable evidence and does not trigger code
  replay; cleanup still follows the existing runtime-identity guard.
- Availability is intentionally sacrificed for an ambiguous execution: after
  the bounded lease, cleanup finalizes an uncertain outcome instead of risking
  a second run of user code.
- Migration and SQLite-backed fault-injection tests protect the journal and
  artifact packaging contract. No live Colab execution is implied.
