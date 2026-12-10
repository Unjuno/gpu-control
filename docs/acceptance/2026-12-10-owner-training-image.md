# Owner training runtime image: bounded CPU verification

This is evidence for one image candidate, not a production release or GPU acceptance.

- Image: `im-3TiKPPIZV4FkMGROkuNe9P`, Modal Workspace `unjuno`, Environment `main`.
- Runtime source commit: `579ea1e78ee05f7130fe18b45dc879071c951255`.
- Base: official Python OCI index `sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f`; builder version `2025.06`.
- Built with Modal SDK 1.5.5; Git installation was limited to 1 CPU, 1 GiB, and 180 seconds. Registry import, image storage, and control overhead are outside that individual step's limit.
- In an isolated network-blocked gVisor CPU Sandbox using Modal SDK 1.6.4: Python 3.12.14, x86_64, glibc 2.41, Git 2.47.3. All five trusted runtime file SHA-256 values matched the specified Git commit. The verification Sandbox terminated with exit code 0.
- An attempted smoke using SDK 1.5.5 failed before Sandbox creation because it does not accept `runtime`. One subsequent comparison used an incorrect manually transcribed expected hash; the final comparison obtained all expected hashes directly from the commit and passed.
- Billing summary immediately afterwards showed metered workspace cost $0.40 and billed cost $0.00 for the current cycle. Billing may be delayed; this is not an exact incremental image-build charge or a guarantee of future cost.

The image has not been configured in Sites or the deployed adapter. No GPU, source-staging transfer, owner-selected workload, private dataset mount, production admission, or ChatGPT-to-GPU acceptance was performed. Platform compatibility with the separately built staging image and real Volume cleanup remain unverified. The adapter must be deployed with `modal==1.6.4` or a separately reviewed compatible SDK.

## Provider adapter deployment

After the image-only check, provider adapter version `v36` was deployed to
`unjuno/main` from isolated committed source `97f2d6c7f91f9d217263303d4c9f5e8b99c6ef11`
using Modal SDK 1.6.4. The GitHub App connection, owner authorization,
capabilities, training list, and a historical MAP status were read successfully
through the existing MCP after deployment. The historical MAP result still has
cleanup state `unknown`.

At this observation, owner-selected execution was still disabled: the Sites
runtime profile was unconfigured, the adapter runtime profile and control-plane
identity were unconfigured, and admission was false. No GPU Sandbox was started.
The immediately observed Workspace billing summary remained $0.40 metered and
$0.00 billed; reporting may lag actual consumption.

## Unreleased cancellation and crash recovery work

A local, not-yet-deployed candidate serializes a run's status, submit and
cancel actions and records GPU start intent before allocation. Offline tests
exercise overlapping cancellation and a lost GPU-create response. The provider
adapter does not yet supply a verified terminal holder identity for lock
recovery. An interrupted holder can therefore leave a run locked; this is an
availability blocker, not evidence that recovery is complete. The proposed
recovery protocol and Modal ASGI call identity must be independently verified
before enabling owner-selected admission. A missing sandbox after an ambiguous
GPU create now preserves source and returns unknown cleanup in the candidate.
