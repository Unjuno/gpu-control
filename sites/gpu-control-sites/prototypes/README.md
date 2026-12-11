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

Run the offline prototype tests with:

```sh
node --test sites/gpu-control-sites/prototypes/kaggle_artifact_cache.test.js
```
