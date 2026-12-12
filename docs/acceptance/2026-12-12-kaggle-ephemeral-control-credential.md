# Kaggle short-lived control credential: candidate evidence

The account credential currently available to the existing adapter has the
account-wide `resources.admin:*` role. Attempts to derive the narrower
permission scopes used by the original owner-selected candidate were rejected.
That role is **not** restricted to a single notebook or dataset.

The candidate can mint and introspect a fresh, short-lived role for fixed
control-plane operations. The root token stays in the existing Modal provider
adapter, and each single-use readback function or fixed sender Sandbox receives
only the temporary Kaggle token in a per-call Modal Secret. Sender code cannot
execute repository source; the sender's network is limited to the Kaggle API
and, for a Dataset upload, the signed Google Storage upload endpoint. Kaggle
notebooks, repository code, Sites responses and MCP clients receive neither
credential. This is a broader provider permission than a read-only or
resource-scoped token; it is not described as one.

On 2026-12-12 a CPU-only live diagnostic verified that Kaggle issued a token
with an actual expiry and the expected account and role. A disposable Modal
function received the temporary token through `Function.with_options`, while a
base Secret and unrelated provider credentials were absent. The same function
successfully performed the fixed quota and kernel-token readbacks, reporting
only validated booleans and quota metadata. Its Modal app was subsequently
observed stopped with zero tasks. No GPU job was created. The diagnostic does
not establish full workload isolation, a successful Dataset upload, a running
Kaggle experiment, artifact recovery, or production readiness.

The fixed uploader was then exercised with a private synthetic Dataset and no
GPU. The first attempt exposed two provider behaviors missing from the offline
fixtures: the resumable upload URL used the Google APIs Storage upload path,
and Kaggle expanded a file named `source.zip`. The first successfully created
fixture was identified by its exact owner, generated slug, privacy, title and
synthetic file contents; deletion was accepted and it disappeared from the
owner listing. A subsequent upload using `source.gcbundle` preserved the
archive bytes. The Dataset was private, and the source and wheel hashes were
independently verified through the provider readback path. Its deletion was
also accepted and it disappeared from the owner listing. The sender Sandbox
terminated and the Modal app stopped; provider-side physical deletion was not
independently established. An earlier attempt was absent from the owner listing
but direct lookup returned 403, so that observation is not definitive deletion
proof. A separate traced attempt stopped before the Dataset-create request.

The mode is opt-in on both Sites and the provider adapter. The existing exact
scope path remains available, and the candidate remains closed unless the
normal owner, budget, quota, source, dispatch and readiness gates also pass.
The broad short-lived role still grants account-wide access to any holder until
it expires; the security boundary therefore depends on the trusted fixed worker,
per-call secret handling, network controls and absence of repository execution
inside that worker. Complete a security review and live lifecycle acceptance
before enabling this mode for real experiments.

## One synthetic GPU-enabled submission

On 2026-12-12 a single synthetic, private Kaggle kernel was submitted after
the authenticated quota check reported sufficient time. The Dataset's source
and wheelhouse hashes were independently verified before submission. The
sender Sandboxes terminated, but the original listing-based reconciliation
could not find the kernel and initially left submission uncertain.

The exact owner/slug/version API subsequently returned that same private
kernel with the expected Dataset, GPU setting, disabled internet and runner
SHA-256. Its provider state was `error`; the downloaded, schema-validated
result reports `TRAINING_SETUP_FAILED`. The attempt did not establish actual
GPU use or a successful training result. The synthetic Dataset is still
private and retained for diagnosis; provider-side GPU cleanup is not
independently confirmed.

This live failure exposed two compatibility defects. Kaggle's list/search
omitted the existing private kernel, so exact readback now uses the direct
versioned API and still checks owner, privacy and current version. Kaggle also
returned a `www.kaggleusercontent.com` output URL; output-only reads now
accept that exact HTTPS host without forwarding Kaggle credentials or
following redirects. Dataset and upload URL allowlists are unchanged. A
random nonexistent kernel returned HTTP 403, so 403 is not treated as proof
of absence. Generated runners now report a small, fixed set of setup failure
codes without exposing raw exceptions. These fixes do not by themselves prove
that the next GPU run will succeed or that the product is deployed.

## Token issuance rate limit and continuation

A later synthetic fixture was staged as a private Dataset and its input hashes
were independently checked. Its kernel sender was not created: issuing the
temporary control credential failed before the create call. A separate bounded
issuer diagnostic observed HTTP 429 on `GenerateAccessToken`. After several
minutes, a single fenced continuation rechecked quota and the same private
Dataset, but credential issuance again failed before the sender was created.
The continuation's sanitized error did not independently classify that failure
as another 429. No GPU job was started for this second fixture. Its private
Dataset remains for recovery, and no ambiguous kernel request was retried.

After a longer wait, one more fenced continuation revalidated the same Dataset
and free GPU quota. The updated issuer classification returned
`credential_rate_limited` before a sender Sandbox was created; no second
kernel or GPU job was started. The 120-second cooldown may be a bounded client
fallback and is not evidence of when the Kaggle limit will reset. The diagnostic
Modal app stopped.

After the provider's issuance limit cleared, a later diagnostic returned an
`AuthError` during Sandbox creation and conservatively recorded the result as
uncertain. That diagnostic's controller mistakenly used
`restrict_modal_access=True`. A separate read-only comparison returned
`auth_error` for the restricted Function and `allowed` for the trusted
controller. Another CPU-only trusted controller created a network-blocked
Sandbox and observed its termination. The diagnostic controller has been
corrected to allow Modal control-plane access; the isolated sender remains a
separate Sandbox. These checks do not prove that the earlier Sandbox or Kaggle
kernel was absent. A direct lookup of that exact kernel and a random absent
kernel both returned 403, so the earlier run remains uncertain and was not
resubmitted. The production adapter API already runs as a trusted control
Function; the diagnostic change is not a production deployment.

The owner-requested read-only recheck found the exact synthetic Dataset private
and verified its input hashes. The exact kernel lookup still returned 403,
as did a randomly generated absent kernel; the provider status was unavailable.
The original Modal app's Sandbox listing returned zero entries, which is not
proof that no Sandbox ever existed. The Kaggle submission therefore remains
uncertain: no second submission was made, and the Dataset was retained.

Another read-only comparison using the same account and credential recovered
the earlier private fixture's exact kernel, its `error` state and its output;
the target fixture and a randomly absent kernel still both returned 403. This
rules out a blanket inability of that credential to read private kernels, but
does not prove that the target kernel is absent.

A separate, deliberately restricted CPU Function reproduced `AuthError` while
creating a network-blocked Sandbox. Its sanitized traceback placed the error
at Modal SDK 1.6.4 `_impl_v2.py:199`, during `get_token`, before the
`SandboxCreateV2` call at line 201. This supports the controller configuration
diagnosis. The original error did not record a traceback, however, so the
reproduction alone does not establish exactly where the original attempt
failed. The target remains uncertain and has not been resubmitted.

The candidate now reuses an introspected control credential in the trusted
adapter process while its verified expiry, with a safety margin, leaves enough
time for the requesting operation. Concurrent readiness calls share a lock,
and account or root-token changes cannot reuse the prior credential. A failed
renewal discards the old entry. The credential is held only in process memory,
is not passed to owner code, and has a maximum provider expiry of 15 minutes;
it remains an account-wide credential during that period. Container restarts
and separate adapter processes do not share the cache, and a provider rate
limit can still block issuance. Offline concurrency, expiry and rotation tests
are not evidence that this fix resolves the live rate limit.

An issuer HTTP 429 is now classified separately from unknown quota. Concurrent
requests in the same adapter process share a bounded cooldown; its delay is a
retry suggestion, not a guarantee that Kaggle's limit has reset. When observed
during readiness, Sites returns `KAGGLE_CREDENTIAL_RATE_LIMITED` before a stage
or budget reservation is created. This does not automatically retry an
ambiguous sender or undo its one-shot claim.
