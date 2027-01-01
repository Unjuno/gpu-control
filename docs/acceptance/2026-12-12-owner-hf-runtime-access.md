# Owner-selected Hugging Face Space access: diagnostic evidence

The private `Unjuno/gpu-control-owner-eval` Space was visible in the owner's
signed-in browser and showed ZeroGPU hardware. A repository-scoped, read-only
GitHub Actions trusted publisher was added for the single diagnostic workflow.
An exchanged short-lived token could read the Space repository metadata but
the fixed Space `/config` request returned HTTP 404; the CPU filesystem probe
did not execute. Repository visibility is not treated as runtime authorization.

On 2026-12-12, a separate read-only Modal function checked the existing named
provider credentials against this fixed Space without returning token values or
provider response bodies. The configured Space-read and artifact-write tokens
each received HTTP 404 from the Space repository, runtime, and fixed Space
config endpoints. The separate artifact-read token was not configured in that
Secret. HTTP 404 does not distinguish a nonexistent resource from insufficient
access; the browser's Space settings independently showed the private Space.
The diagnostic app stopped and started no GPU.

The Hugging Face access-token settings page in the signed-in browser requested
password confirmation before showing the token settings. A different, narrower
credential for this Space may permit a controlled CPU probe, but has not been
created or validated here. A successful Space connection alone would not prove
that arbitrary repository code is isolated from credentials, that paid credit
cannot be consumed, or that the owner-selected evaluation path is deployed.

After the owner added a separate limited Secret, a fixed CPU diagnostic reached
the private Space and reported its dummy filesystem rule enforced; that probe
explicitly does not establish complete isolation. The ZeroGPU quota API
reported 300 seconds remaining. A subsequent fixed 30-second GPU diagnostic
completed a matrix multiplication on an NVIDIA RTX PRO 6000 Blackwell MIG GPU;
its returned checksum matched the expected value. No repository code or user
checkpoint was used. The diagnostic Modal app stopped, but independent
provider GPU cleanup and the complete owner-selected execution path remain
unverified. This is not evidence that the candidate has been deployed.

An additional CPU-only check on the existing private Space, using its fixed
`namespace_diagnostic` entrypoint, returned `state=unavailable`, exit code 1,
and `operation_not_permitted` for `unshare --user --map-root-user --net`.
This establishes that this attempted user-plus-network namespace configuration
is unavailable in the current Space runtime; it does not prove that every
isolation mechanism is unavailable. In particular, the RunPod bubblewrap
approach cannot be assumed to work here. No new GPU or repository code was
run in this check. Arbitrary-code execution remains disabled until a separate
isolation boundary and the end-to-end execution path are verified.

The owner-controlled private Space was updated with a CPU-only disposable
subprocess diagnostic and its screen returned `state=enforced` for blocking
one `socket` syscall with seccomp. The Space itself remained private; this
did not start a GPU or execute repository code. This shows one kernel filter
is usable in that runtime, not that all network paths, process access,
credentials, CUDA or the complete untrusted-code boundary are isolated.
The earlier user/network namespace restriction still applies. Space commits
`812b1e3dba7744dfd3a51f664be9bc3b447fe44d` and
`c13cbf8175bda8aad4576803bb9205721769d862` contain the fixed diagnostic and
the button respectively; they are not the GPU Control production release.

## Combined child fixture (2026-12-20 UTC)

The private Space at revision `947014013b0c357bafb55a9535ca1df98a3fb4fb`
returned `fixture_passed`, `isolation_verified=false`, `gpu_requested=false`
through the authenticated Gradio button **Check combined child policy (CPU)**.
Reproduce the embedded fixture with
`python workloads/hf-owner/space_probe.py` and exercise the rendered function
with `pytest tests/test_hf_child_policy.py`. The disposable child reads dummy
input, writes scratch output and checks rejection of unrelated reads, a
symlink to a private dummy file, source writes, inherited file access, socket
creation, socketpair and kill(0-signal). No repository or checkpoint is sent.
This baseline prohibits device ioctl and thread creation. It cannot by itself
serve CUDA workloads. No claim of GPU isolation, cost, cleanup or execution
admission follows from this result.
