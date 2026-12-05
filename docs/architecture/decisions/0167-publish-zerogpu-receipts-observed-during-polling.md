# ADR 0167: Publish ZeroGPU receipts observed during status polling

Status: accepted; source implemented, not deployed

Context: ADR 0166 made terminal receipts durable when the Modal adapter's
initial `/evaluate` or explicit `/status` reconciliation call returned a
terminal ZeroGPU result. The normal MCP `experiment_status` and
`experiment_result` path instead called the adapter's `capture`/`inspect`
method. If `/evaluate` initially returned `running`, a later normal status
poll could observe the terminal result without invoking the receipt callback.
The Sites response would usually persist that result, but a lost adapter
response followed by a Space restart could still erase the only provider copy.

Decision: while an owner-bound Hugging Face run is submitted, has no durable
receipt, and its saved callback capability remains unexpired, Sites
re-derives the same run/fingerprint/request-bound capability from the existing
adapter HMAC key for status and result calls. The authenticated adapter passes
it only to the Hugging Face backend. When a fresh `/status` poll returns a
terminal receipt, the backend posts it to the existing fixed Sites callback
before returning its observation. If D1 already contains the receipt, Sites
passes that receipt instead and does not derive or send another capability.
The provider handle never stores the bearer capability, and it is not returned
to the MCP client.

The Space API, D1 run ledger, receipt format, result normalizer, and cleanup
evidence contract are unchanged. Callback failure does not claim completion
was durably recorded and does not alter the ordinary provider observation or
cleanup state. A missing receipt remains unresolved and must never trigger a
replacement run.

Consequences: both initial evaluation and later status polling can persist a
terminal result before the adapter response returns to Sites. The same HMAC
key must remain stable until the callback capability expires, as documented
in ADR 0166. This does not close the failure window where the Space loses its
in-memory result before any adapter call observes it. Tests cover the normal
Sites status capability flow and a terminal result returned by a fresh adapter
status poll. The change is source-only; exact-head CI, production migration,
Space revision coordination, deployment, and live acceptance remain release
gates.
