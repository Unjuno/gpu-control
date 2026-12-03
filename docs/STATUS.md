# Project status

**Last checked:** 2026-12-04 (Asia/Tokyo)
**Main:** `7c4ea0b0649c8b87ab0b92b6dc5eb528f84726cb`  
**Product target:** Modal, Kaggle, Hugging Face Hub/ZeroGPU, and RunPod. The
Colab retirement is a source candidate, not a deployed change.

This file is the compact current source/release snapshot. GitHub owns live PR,
branch, check, and deployment facts; the GPU Control MCP owns current Site
readiness. Historical notes preserved from the prior status file are in
[`STATUS-history-through-2026-12-01.md`](STATUS-history-through-2026-12-01.md).
Architecture batches and local verification are in the
[refactoring progress ledger](architecture/refactoring-progress.md).

## Candidate topology

All listed PRs are open and unmerged. PRs #74–#80 are Draft and form the
sequential architecture stack from `main` through stack-07. The later branches
are not one combined candidate:

| PR | Verified source head | Base | State and scope |
| --- | --- | --- | --- |
| [#72](https://github.com/Unjuno/gpu-control/pull/72) | `eac60eaa6bfbf0088a5a9392ece840a17afa8810` | stack-07 (`6eb9cb69`) | Open; provider lifecycle and cleanup reconciliation |
| [#81](https://github.com/Unjuno/gpu-control/pull/81) | `551684712d070b98588108aded47c9c75f083cca` | #72 (`eac60eaa`) | Draft; retire Colab execution and reconcile four-provider lifecycle |
| [#82](https://github.com/Unjuno/gpu-control/pull/82) | `2ab57724791a6964b793c53834df211d8c8dd967` | stack-07 (`6eb9cb69`) | Draft; architecture and ownership refactoring, parallel to #72/#81; A283–A291 provider-runtime, configuration-owner, and CI/Sites inventory guards; A291 exact-head checks pending |
| [#83](https://github.com/Unjuno/gpu-control/pull/83) | `a7bc548cb4347cc1459ca211895519b9144b8fad` | #81 (`55168471`) | Draft; harden MCP authentication principal selection |
| [#84](https://github.com/Unjuno/gpu-control/pull/84) | `566ad87ee3681c86ba34a46e8128fa6e8b799aa8` | #81 (`55168471`) | Draft; All repositories GitHub App installations, parallel stack on #81 |

At the recorded heads, the normal CI, provider/Gateway, and Project bridge
workflow runs succeeded for #72, #82, and #84. PR #83's normal CI and Project
bridge checks pass. PR #81 has the normal CI, provider/Gateway, and Project
bridge checks passing; its RunPod image workflow's build job succeeded and
the `publish-image` job was skipped. For PR #82, exact-head checks for
`cf2c9fa3a9f7cf5cae7ece4be333ad9f477dec30` are CI run `47153729002`, Sites
provider runtime offline tests `47153728806`, and Project bridge tests
`47153728852`. PR #82 A266 head `05fdfbf0e2b0da0e054088469bd0d8de69822065`
passed exact-head checks: CI run `47155681322`, provider runtime offline tests
`47155681279`, and Project bridge tests `47155681535`. These results validate
only their recorded source heads, not a merge or deployment. PR #82 A267 head
`73e2d785b3ca0c84b19112df92387f6ae10a9056` passed exact-head checks: CI run
`47157183621`, provider runtime offline tests `47157183413`, and Project bridge
tests `47157184163`. A287 implementation commit
`3b1632a966be0f952c735ce8a39d71b83cfa1d2d` passed CI `47189907082`,
provider/Gateway contracts `47189907023`, and Project bridge tests
`47189906993`. A288 source head `8e27370e0f3bbafe5e8b7ca44a8bd7269166003e`
passed CI `47191339452`, provider/Gateway contracts `47191339467`, and Project
bridge tests `47191339676`. A289/A290 source head
`acc16a71a76872f0b87d88830297e4b55fba61a4` passed CI `47193642422`,
provider/Gateway contracts `47193642523`, and Project bridge tests
`47193642486`. It corrects GitHub App setting owners and guards the CI
environment inventory against workflow drift. The current documentation refresh at
`b8b5a5d6ab47824ddb8d7d6fd52053793e9596b6` also passed all three workflows.
The subsequent status/progress refresh at `fb78eb8a66f04832eb7a4a3bd4ce2a92bddc4858` passed CI run `47157768217`, provider runtime offline tests `47157768344`, and Project bridge tests `47157768440`. PR #82 A268 head `0203807bbcddc19bd7c08fc9f44b310c58a0eea3` passed CI run `47160107919`, provider runtime offline tests `47160108367`, and Project bridge tests `47160108216`.

PR #82 A269 head `ec7c2cd382c52b0602c76d6c7c495de51c99b653` passed CI run
`47161822004`, provider runtime/Gateway contracts `47161821746`, and Project
bridge tests `47161822024`.

PR #82 A270 code head `5fcdf6871136a41160ebb8a7b5558032d9a9e764` passed CI run
`47163732847`, provider runtime/Gateway contracts `47163732904`, and Project
bridge tests `47163733090`. The latest progress-documentation head
`44b1925aeb54ad2d3a6b95d082b06dd8aa0ba49e` also passed CI run `47165010550`,
provider runtime/Gateway contracts `47165010606`, and Project bridge tests
`47165010869`. Security setup validation accepted the exact diff, but the scan
launcher returned the worktree-resolution error; no independent findings
report exists.

PR #82 head `b07c963e79eed833d724e525c5d9a8e86b0cc250` passes CI run
`47165302597`, provider runtime/Gateway contracts `47165302886`, and Project
bridge tests `47165302711`.

PR #82 A271 implementation head `41141c4d1511316d5cb005225924fe4899d227e1`
passed CI run `47166722666`, provider runtime/Gateway contracts `47166722633`,
and Project bridge tests `47166722657`.

PR #82 A272 implementation head `01515f9db324056a9c28f522e1bad42cd348b1cf`
passed CI run `47167931051`, provider runtime/Gateway contracts `47167931152`,
and Project bridge tests `47167931054`.

PR #82 A273 implementation head `2c8c5898d3f7c0a8ee06bc7becba7b68a28fdb22`
passed CI run `47169216251`, provider runtime/Gateway contracts `47169216215`,
and Project bridge tests `47169216184`.

The documentation-only PR #82 head `a92c68f2b445695d927dc0fd65ba86fd4866c1e0`
also passed CI run `47169476467`, provider runtime/Gateway contracts
`47169476324`, and Project bridge tests `47169476374`.

PR #82 A274 implementation head `6c5ad0cd0524387c7a54cba26bac9ec01f366fc9`
passed CI run `47170632837`, provider runtime/Gateway contracts `47170632882`,
and Project bridge tests `47170632806`.

The documentation-only PR #82 head `73d44a00b2155310d8a49492ec5ac03ca23277d4`
also passed CI run `47170935980`, provider runtime/Gateway contracts
`47170935817`, and Project bridge tests `47170935830`.

PR #82 A275 implementation head `e4bbbe874c358d340a88008ad954fa869df96ca9`
passed CI run `47172037144`, Sites provider runtime/Gateway contracts
`47172036840`, and Project bridge tests `47172036736`.

PR #82 A276 implementation head `8b97ff5f9f089f926034daa36b3f4716b125885f`
passed CI run `47173234830`, Sites provider runtime/Gateway contracts
`47173234949`, and Project bridge tests `47173234801`.

The documentation-only PR #82 head `72f60b604dac86545c24303fa16c9213723ded7a`
also passed CI run `47173497136`, Sites provider runtime/Gateway contracts
`47173497115`, and Project bridge tests `47173497392`.

The documentation-only PR #82 head `3635043842fb9bc34eef137cf09adc8fd20a3952`
also passed CI run `47174458418`, Sites provider runtime/Gateway contracts
`47174458402`, and Project bridge tests `47174458435`.

PR #82 A278 implementation head `5a2be4e02cd1bc88e15a286bb14349b1ef8b22aa`
passed CI run `47175799360`, Sites provider runtime/Gateway contracts
`47175799369`, and Project bridge tests `47175799437`.

PR #82 A279 implementation head `2d5b3483ece31d596eed79771b305465720d9d35`
passed CI run `47177888603`, Sites provider/Gateway contracts `47177888523`,
and Project bridge tests `47177889145`. The PostgreSQL backup-integrity test
ran in the PostgreSQL contract job. PR #82 remains Draft and unmerged.

PR #82 A280 implementation head `c829eb095a923f716ca9fa4da79678f4bdd822cc`
passed CI run `47179072958`, Sites provider/Gateway contracts `47179072735`,
and Project bridge tests `47179072809`.

PR #82 A281 implementation head `a31c685268b2121ca05ffb2dfc4eb4fad132463e`
passed CI run `47179593735`, Sites provider/Gateway contracts `47179593741`,
and Project bridge tests `47179593957`. The Gateway test-module CI ownership
guard runs in `gateway-api-contracts`.

PR #82 A282 architecture-inventory documentation head
`5fe5f4c33916d34e9d5f052c7a9bee5b7671ddf7` passed CI run `47180795065`, Sites
provider/Gateway contracts `47180795262`, and Project bridge tests
`47180795140`.

PR #82 A283 code head `8e61b56846dff33f3b6114f0b287b58d6f272dff` moved
Kaggle quota parsing into the provider-runtime contract shared by execution
and free-provider inventory. Its architecture-record head
`6ff29e6b77b066abbb29380786e40a2a2efc78ef` passed CI run `47183075225`, Sites
provider/Gateway contracts `47183075358`, and Project bridge tests `47183075228`.
PR #82 remains Draft and unmerged; this is source/CI evidence, not a deployment
or live-provider verification.

PR #82 A284 source head `36263c9c777f368e7446c503d51b9b59d15d9b32` centralized
the exact Hugging Face artifact parameter validator. Its architecture-record
head `c1c909fc8cf8f89fde4caa5e5d2b131bec03b3bf` passed CI run `47184488857`,
Sites provider/Gateway contracts `47184489143`, and Project bridge tests
`47184489089`.

PR #82 A285 source head `6f881c2c49748023c16c9bf7d4009c3718422f4a` completed
the shared artifact validator migration in the Hub store. Its architecture-
record head `615a992e8d2211536e514e0f0e9732c065d790d9` passed CI run
`47186240720`, Sites provider/Gateway contracts `47186240196`, and Project
bridge tests `47186240345`.

PR #82 A286 graph-inventory head `4b304a8c7b0c61e122886e91b8fedab1bb44590c`
passed CI run `47188061915`, Sites provider/Gateway contracts `47188061896`,
and Project bridge tests `47188063151`.

## GitHub source access

The deployed ChatGPT Site was checked read-only on 2026-12-03 and returned
`GITHUB_APP_NOT_CONFIGURED`; its GitHub connection is not configured and no
repositories are available through that Site.

PR #84 source supports **All repositories** for each personal-account or
organization GitHub App installation. It requests Contents read and Metadata
read; source reads still mint short-lived tokens scoped to one exact
repository. This does not grant write/admin permissions or authorize compute.
The candidate migration is unapplied and the Worker is not deployed. After the
Site administrator configures and releases the App, the owner must install it
with All repositories for each account/organization to connect, then complete
the linked GitHub identity flow. No repository grant has been applied by this
status update.

## Release boundary

- No candidate above is merged or deployed; the live tool catalog can differ
  from every source branch listed here.
- PR #81's Colab retirement and PR #84's all-repository setup remain
  source-only. Do not treat their checks as live capability or as evidence
  that historical Colab resources or sessions are absent.
- No provider run, budget/admission change, GitHub permission change, migration,
  deployment, or credential operation was performed for this refresh.
- Verify the exact current PR head and Site readiness before a release or
  owner-repository access claim. Preserve source, migration, deployment, and
  provider acceptance as separate gates.
