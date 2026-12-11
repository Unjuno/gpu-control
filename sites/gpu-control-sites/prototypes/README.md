# Kaggle artifact page cache prototype

This is an offline prototype and is not included in the deployed Worker.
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

`kaggle_cache_reservation.js` is a separate SQLite-backed reservation
experiment. Its input context must already have been authenticated and
resolved from the persisted owner-bound result. Expired reservations continue
to consume capacity. `kaggle_cache_lifecycle.js` prototypes per-generation
writer claims and deletion verification before capacity release. A failed or
ambiguous writer remains pending: reconciliation is not implemented. Neither
module verifies the assembled artifact's SHA-256, limits provider call charges,
or exposes a production cleanup API. Their test-only tables are not production
D1 migrations. The earlier standalone page-cache prototype is not fenced and
must not be used as a production write path.

Run the offline prototype tests with:

```sh
node --test sites/gpu-control-sites/prototypes/kaggle_artifact_cache.test.js
node --test sites/gpu-control-sites/worker/owner_kaggle_receipt.test.js
```
