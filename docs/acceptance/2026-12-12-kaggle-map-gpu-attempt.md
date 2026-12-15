# Kaggle owner-repository GPU attempt — 2026-12-12

**Outcome: FAIL, GPU use not established.** This was a separate one-shot
diagnostic, not a retry of the earlier submission-uncertain kernel.

- Source: `Unjuno/model-as-a-paper`, pinned commit
  `201099cb37708949cc0531872ede272ab519e70d`, using a private experiment
  overlay and the repository's ten-step synthetic integration entrypoint.
- Run ID: `64298867b1bcf84c408c8f39a3f0dfbf`. Kaggle free GPU quota was
  sufficient for the requested 180-second limit before submission. The private
  source Dataset and its content hashes were verified.
- Exact private kernel version 1 was recovered with `enable_gpu=true`,
  `machine_shape=NvidiaTeslaT4`, internet disabled, matching Dataset and runner
  hash. The dataset sender and kernel sender Sandboxes both reported stopped.
- The kernel's terminal status was `error`. The exact output report showed the
  repository process failed because `torch.cuda.is_available()` was false.
  The fixed runner's separate `nvidia-smi` observation did not identify a GPU;
  that observation alone cannot distinguish a missing executable from missing
  GPU allocation. The diagnostic also expected exactly one name, while Kaggle
  documents `NvidiaTeslaT4` as a two-T4 pool; two returned names would also
  produce this negative observation ([Kaggle CLI GPU shape documentation](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md)). No checkpoint was produced.
- The current setup fix got past the prior virtual-environment failure: this
  run reached the repository's CUDA availability check. Its actual GPU driver,
  allocation and process environment remain unverified; a configured GPU flag
  or available free quota is not proof of an allocated GPU.
- The repository-process launcher discarded the provider's entire environment,
  including `CUDA_VISIBLE_DEVICES` and `LD_LIBRARY_PATH`. A subsequent candidate
  preserves only the provider's validated device selection and a fixed list of
  CUDA library paths; all other environment variables remain excluded. This is
  a compatibility correction, not proof that those variables caused this run's
  failure or that the modified path works on a real Kaggle GPU.
- The private Dataset and kernel output were retained for recovery. Provider
  resource cleanup and any GPU charge or consumption attributable to this run
  were not independently established.

A separate bounded GPU-driver diagnostic was attempted once under unique slug
`gc-driver-2a16cb6ca42c43238c046c47bc583ca6`, after a quota check. Its submit
response was uncertain and exact readback returned 403, which is also returned
for absent private kernels. Its existence and state are unknown; do not retry
or assume absence without a definitive provider observation.

An authenticated, read-only `kernels_list_with_response(mine=True, user=...,
search=..., page_size=100)` lookup returned zero exact matches for this
diagnostic and the earlier uncertain run. It also returned zero matches for
the known private `64298867b1bcf84c408c8f39a3f0dfbf` kernel, whose exact
version had already been observed. This list query therefore cannot establish
that a private kernel does not exist; both uncertain submissions remain
unresolved. No kernel was submitted in the inventory checks.

Neither diagnostic used the live ChatGPT Sites execution path. Kaggle owner
source support is still unreleased and not complete. The older independent
uncertain kernel `0acf6fb70f4d806dad67345e56adcdbf` also remains unresolved.

After the environment-forwarding change, a distinct run
`6271e89fcc79ec2adb300f95f0c7ed66` was prepared using the same pinned source
and a newly generated runner containing that change. The prior source run was
already terminal `error`; the separately uncertain driver diagnostic was not
retried. Provider quota was sufficient, but the short-lived Kaggle token
flow returned a rate-limit error before dataset creation or GPU submission.
The sender and kernel sender were never started. No GPU result exists for
this candidate. Its one-shot marker and existing run identity must be
preserved; any later resumption must first use this recorded pre-submit
evidence, honor the issuer's cooldown, and avoid a duplicate submission.
After a cooldown exceeding three minutes, the same pre-submit attempt was
resumed once. The token flow again returned a rate-limit error before dataset
creation or either sender started. GPU submission remains unattempted. No
further token-issuance retries were made; the provider's longer-term limit
or reset time is unknown.

## Authenticated account UI inspection

The owner account's Kaggle sidebar was inspected without starting an experiment.
The Active Events panel showed zero active events and identified run
`64298867b1bcf84c408c8f39a3f0dfbf`, version 1, as **Failed** with the
configured **GPU T4 x2**. This confirms the provider's reported terminal
state and requested shape, not actual CUDA availability or resource cleanup.
The account's quota display showed `00:00 / 30 hrs`; it does not establish the
precise cost or GPU consumption of that historical run.

The authenticated browser returned “We can't find that page” for both the
uncertain driver notebook and `gc-run-0acf6fb70f4d806dad67345e56adcdbf`.
The account's private work listing did show the corresponding
`gc-source-0acf6fb70f4d806dad67345e56adcdbf` Dataset. A previously known
private notebook was accessible in the same session as a positive control.
The missing pages and zero active events are useful current observations, but
do not prove that those notebooks were never submitted or that all their
resources were released. Do not resubmit either uncertain run.

The account settings describe individually managed API tokens and a separate
legacy credential. No credential was created, expired, or displayed during
this inspection. The token-flow rate limit has not been resolved by these checks.

At 18:04 JST, after a further approximately 20-minute cooldown, the same
pre-submit identity `6271e89fcc79ec2adb300f95f0c7ed66` was resumed once.
The authenticated quota check was sufficient, but the ephemeral-token flow
again returned `KaggleTokenRateLimited` with `retry_after_seconds=120`.
The result reported `dataset=not_started`, `sender_cleanup=not_started`,
`kernel_sender_cleanup=not_started`, and `gpu_execution=not_started`.
The Modal control app reported completion; no Kaggle result or GPU evidence
was produced. This provider response does not establish when the rate limit
will reset, and repeated issuance attempts have not resolved it.

At the time, the diagnostic used the same sanitized exception for token
introspection and generation. These records therefore cannot establish which
operation returned 429. A later source change records only the operation label,
without credentials or provider response bodies. It has not been deployed.

At 18:07 JST a separate CPU-only diagnostic ran the updated token flow once,
without creating a Dataset or GPU job. Parent-token introspection succeeded;
`GenerateAccessToken` returned 429 with a 120-second retry signal. This proves
the generation endpoint was rate-limited for that request, not which endpoint
returned 429 in the earlier attempts. No token or provider response body was
recorded. The Modal diagnostic app reported completion.

A subsequent read-only listing of Modal `main` Secret names found only the
existing worker, adapter-auth, and HF evaluation Secrets. The separate Kaggle
`gpu-control-kaggle-read-only`, `gpu-control-kaggle-dataset-only`, and
`gpu-control-kaggle-kernel-only` Secrets required by the alternative scoped
credential mode were absent. This is a configuration observation, not proof
that Kaggle can issue the required scoped credentials or that a newly issued
credential would avoid the account's rate limit. No Secret values were read
and no credential was created or revoked during the listing.

## 2026-12-15: same pre-submit candidate resumed once

The previously recorded candidate `6271e89fcc79ec2adb300f95f0c7ed66` was
resumed exactly once after the earlier attempts had returned before Dataset or
kernel submission. A new exclusive local marker prevents repeating this attempt.
The run used the same pinned MAP repository source and runner hashes, with a
private synthetic ten-step experiment and a 180-second runtime. No other
uncertain run was resubmitted.

- Kaggle free quota was sufficient at preflight. The private Dataset was
  verified against the source and wheelhouse digests, and its kernel version 1
  reported `complete` with GPU enabled, `NvidiaTeslaT4`, internet disabled and
  the matching Dataset. An independent readback verified the runner hash.
- The fixed diagnostic observed a `Tesla T4`. The exact pinned smoke script
  checks CUDA availability, moves the model and input tensors to CUDA, performs
  ten forward/backward optimizer steps and synchronizes CUDA; the result
  reported success and ten steps. Initial loss was `9.795000076293945`, final
  loss `9.745607376098633`. This is synthetic integration evidence, not a
  scientific training result.
- The initial result reader verified the checkpoint hash. A second reader with
  a 1 MiB read limit could not recover that checkpoint and reported
  `cleanup_pending`; it did retrieve the same metrics. The metrics do not
  contain a `gpu_used` field: the diagnostic's `fixture_gpu_used=false` was a
  missing-field comparison, not evidence that CUDA was unused. The general
  provider result correctly remains `completed_gpu_unverified` until trusted
  GPU execution evidence is carried through the product contract.
- Both temporary Modal sender Sandboxes reported stopped. The private Kaggle
  Dataset and output were retained, and independent GPU resource release and
  precise usage/cost were not established. The run was invoked through the
  diagnostic control function, not through the production ChatGPT MCP, and
  is not present in its central run history. Therefore it does not complete
  the ChatGPT end-to-end acceptance.

No retry is authorized merely because later result or cleanup reads are
inconclusive; reconcile this exact run and provider resource instead.

## 2026-12-15: direct owner account recheck

The signed-in Kaggle UI was used to inspect both existing private notebooks
without starting or retrying either job. Version 1 of
`gc-run-6271e89fcc79ec2adb300f95f0c7ed66` was displayed as a successful
24.7-second notebook run with GPU T4 x2 configured. Its hardware artifact
reported two visible devices and `Tesla T4`; the saved result reported exit
code 0, ten synthetic steps and a 178,349,951-byte checkpoint. That same
result labels GPU activity `unverified`, so device presence and notebook
success must not be presented as independent evidence of CUDA use. The
checkpoint's stored digest is a provider artifact assertion, not a new
independent full-file hash verification.

The earlier `gc-run-64298867b1bcf84c408c8f39a3f0dfbf` result remained failed
with exit code 1 and a CUDA-unavailable error. Kaggle's Active Events UI showed
zero active events at this observation. This is current UI evidence, not a
per-resource cleanup receipt, cost statement, or proof about unrelated
uncertain submissions. Neither notebook is a completed ChatGPT-to-Sites run.

### Independent checkpoint readback

The exact existing `6271e89fcc79ec2adb300f95f0c7ed66` checkpoint was downloaded
from its private Kaggle output using the authenticated owner UI. The browser
saved it under `checkpoint.zip` despite the output entry being named
`checkpoint.pt`; no archive unpacking or model loading is implied by that
filename. The complete downloaded byte stream was 178,349,951 bytes, and a
local independent SHA-256 calculation yielded
`bc450720ff6b5a6fc09cc2a829a746b8236c271b6339ddd6596d9e1cf4565c53`, matching
the saved provider result descriptor. This verifies these downloaded bytes
against that descriptor; it does not prove checkpoint usability, a separate
GPU execution measurement, provider cleanup, or automated retrieval through
the production MCP. No job was launched for this verification.
