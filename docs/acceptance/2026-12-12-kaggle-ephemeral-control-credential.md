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
