# Kaggle artifact page cache prototype

The page transport is included in the Worker but its partial-checkpoint route
always rejects before provider or storage operations, including when flags are
set. It must remain closed until the unresolved cost, expiry and cleanup
controls below have been addressed. The
full-file verifier remains an internal operation, not a public MCP action.
It batches adjacent small reads into bounded pages and binds cached objects to
the owner, run, plan fingerprint and expected full-artifact checksum. A page
checksum only checks the cached page against its stored metadata: it does not
establish the full artifact checksum or GPU usage.

Before production use, implement and review a durable, bounded reservation
for total cache bytes and provider calls; expiry and cleanup; owner-authorized
cache invalidation fenced against in-flight writers; whole-artifact SHA-256
verification and recovery; and an authenticated, bounded provider-page
transport. Account for Modal calls, R2 storage and operations, and network
charges. Do not enable the route based on these tests.

The SQLite-backed reservation module is an experimental implementation.
Its input context must already have been authenticated and
resolved from the persisted owner-bound result. Expired reservations continue
to consume capacity. `kaggle_cache_lifecycle.js` prototypes per-generation
writer claims and deletion verification before capacity release. It can stream
written pages into a full SHA-256 comparison using Cloudflare's DigestStream;
tests use a Node stand-in and do not prove the deployed Sites runtime supports
it. Verification has per-invocation and workspace-day page-read limits, which
are not a dollar cap and do not count every cleanup or storage operation. A
failed or ambiguous writer remains pending: reconciliation is not implemented.
The modules do not limit provider call charges or expose production APIs. Their
test-only tables are not production D1 migrations. Cleanup deletes at most 64
confirmed pages per invocation and retains its reservation until all pages
are confirmed deleted. The caller must retry `cleanup_pending`; there is no
production scheduler or automatic recovery yet. The earlier standalone
page-cache prototype is not fenced and must not be used as a production write
path.

Full verification currently uses one R2 read per cache page in a single
invocation. Each cache page combines at most two separately validated 960 KiB
provider reads. A 1 GiB artifact therefore needs 547 R2 page reads for the
hash pass, plus database and other requests. This is still unverified on the
deployed Sites runtime: its actual subrequest, CPU and wall-time limits must be
tested before claiming large-artifact support. Provider fetches remain counted
individually, and an interrupted second fetch does not save a partial page. See
[Cloudflare Workers limits](https://developers.cloudflare.com/workers/platform/limits/).

Run the offline prototype tests with:

```sh
node --test sites/gpu-control-sites/prototypes/kaggle_artifact_cache.test.js
node --test sites/gpu-control-sites/worker/owner_kaggle_receipt.test.js
```
