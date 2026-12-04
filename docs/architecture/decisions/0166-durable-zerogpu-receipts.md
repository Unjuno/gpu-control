# ADR 0166: Persist ZeroGPU completion receipts in the existing run ledger

Status: accepted; source implemented, not deployed

Context: the approved Hugging Face ZeroGPU Space keeps `/evaluate` and `/status`
receipts in process memory. Sites D1 persists an adapter observation only
after the Modal adapter receives and returns it. If the Space restarts after
computation but before that observation reaches D1, the deterministic request
ID prevents a replacement allocation, but the result is unrecoverable and the
run remains `PROVIDER_STATE_UNAVAILABLE`. Hugging Face documents the default
Space filesystem as ephemeral and recommends attached Buckets for data that
must persist across restarts ([Spaces storage](https://huggingface.co/docs/hub/main/en/spaces-storage)).
Adding such a storage resource would create a new account-level storage and
cost surface.

Implementation: keep Sites D1 as the sole owner-visible run ledger and add
receipt fields to the existing `gateway_delegated_plans` row. At submit, Sites
derives a deterministic, domain-separated HMAC capability from the existing
Sites-to-adapter HMAC key and binds it to run, fingerprint, request ID, and a
bounded expiry. The existing owner-scoped D1 row binds that run to its owner. D1 stores only its SHA-256 digest. The capability travels
only inside the authenticated Sites-to-Modal-adapter request; it is not sent
to the Space, MCP client, workload, or logs.

After the pinned Space's `/evaluate` call returns, the trusted Modal adapter
posts the raw terminal receipt to a fixed Sites callback URL. This runs after
the Space's `@spaces.GPU` function has returned, so the ZeroGPU allocation has
been released. The callback verifies the HMAC before querying D1, then checks the run,
deterministic request ID, expiry, and stored capability digest. It uses a
write-once compare-and-set on the same D1 run row. Invalid random capabilities
are rejected before a D1 read. The adapter rejects HTTP redirects so the bearer
capability cannot be forwarded to another host. Identical retries are idempotent; conflicting or stale receipts are
rejected. On later status/result reads, Sites passes the saved raw receipt over
the authenticated adapter channel. The existing Python provider adapter checks
its request binding and performs the one authoritative result normalization.
No new run ledger or result normalizer is introduced.

The receipt means the provider evaluation handler returned; it does not itself
claim cleanup. Cleanup remains a separate adapter lifecycle observation and
must not be inferred from the callback alone.

Consequences and release gates: this reuses the existing Sites/D1 control
plane and adds no provider or storage vendor, but adds a public HTTPS ingress,
an append-only D1 migration, a one-day run-scoped bearer capability, bounded
callback retries, and a callback cost surface. Offline tests cover migration
compatibility, invalid/expired/cross-run capabilities, duplicate and conflicting
receipts, exact request identity, result normalization, and the unresolved
cleanup boundary. Independent review initially found redirect-based capability exfiltration and
unauthenticated D1 read amplification. The source now rejects redirects and
verifies the domain-separated HMAC before D1 access; focused regressions cover
307/308 redirects and invalid-token bursts. A follow-up independent review confirmed both findings are fixed and found no
additional issues. Exact-head CI remains required. The existing HMAC key must remain stable for the
short receipt lifetime; rotating it can invalidate in-flight callbacks and leave
the run unresolved.
The migration is source-only and unapplied; deployment has not occurred. The
Space API contract stays unchanged. No credential, bucket, provider account,
or account setting was changed.
