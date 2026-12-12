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
