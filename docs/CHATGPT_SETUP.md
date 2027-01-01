# ChatGPT Sites setup and operations

> Start with the [ordinary chat quick start](#quick-start-from-an-ordinary-chatgpt-conversation).
> Check [project status](STATUS.md) for the last verified Sites release.
> GitHub and Sites have separate source revisions. The v72 snapshot below
> is historical.

## Supported production architecture

In ChatGPT, select **GPU Control — ChatGPT実験管理**. The Site is publicly
viewable. Only the authenticated owner can use its experiment tools or
read run history through the production MCP endpoint.

`https://gpu-control-sites.unjuno.chatgpt.site/mcp`

The compute providers are exactly:

1. Modal
2. RunPod
3. Kaggle
4. Hugging Face

Railway, Vercel, Neon, an external PostgreSQL database, and a separately hosted
Gateway are not production dependencies. Historical documents may mention
those systems, but they must not be recreated for this path.

```text
ChatGPT authenticated owner
  -> Sites MCP Worker (owner check)
     -> D1: plans, owner binding, one-use authorization, budgets, run state
     -> R2: bounded immutable result artifacts
     -> Registered workloads or validated, commit-pinned owner repositories
        -> Modal CPU processing and GPU training
        -> RunPod GPU evaluation with individual paid plan approval
        -> Kaggle private notebooks for training and evaluation
        -> Hugging Face private artifacts and short ZeroGPU evaluations
```

The owner can name a connected GitHub repository and a supported evaluation
file in chat. GPU Control pins the commit and checks the source, execution
profile, budget and authorization for the selected provider. The Modal
provider adapter keeps credentials server-side. Chat input cannot supply a
shell command, image, provider URL, credential, owner ID or arbitrary
environment variable.

## Historical verified state (Sites v72, 2026-11-23)

As of the Sites v72 publication:

- the Site and generated MCP plugin are published;
- D1 migrations through `0020_modal_gpu_budget.sql` are applied;
- `experiment_capabilities` reports all four providers;
- Modal CPU is configured and admitted;
- RunPod is configured and its fixed real-GPU canary has completed with
  authenticated result and cleanup evidence;
- the fixed Modal T4 canary has completed with authenticated result and cleanup
  evidence; its admission is closed between explicitly bounded runs;
- Kaggle and Hugging Face are configured behind the authenticated Modal adapter;
  the fixed Kaggle Tesla T4 training run and its dependent private artifact plus
  Hugging Face ZeroGPU evaluation round trip have live acceptance evidence;
- Kaggle and Hugging Face each have an independent D1 policy of exactly `$0`
  per run and `$0` per month, with paid fallback prohibited;
- the former macOS Keychain Runner is retired and must not be restored.

This is deployment and control-plane evidence. It is not a substitute for a
fresh bounded canary, terminal result validation and cleanup evidence for each
enabled provider.

## ChatGPT connection

Publishing a Site with the `mcp` capability creates its ChatGPT plugin. ChatGPT
continues to use its trusted Sites owner identity. Other MCP clients are
intended to use the same endpoint through the owner-bound OAuth flow described
in [`MCP_CLIENTS.md`](../sites/gpu-control-sites/MCP_CLIENTS.md). They use the
same owner ledger. Check a fresh read-only handshake in each client.

1. In ChatGPT, open Plugins and select the personal plugin created by
   **GPU Control — ChatGPT実験管理**.
2. Install or connect it if it is not already connected.
3. Start a new chat after installation if the tools do not appear immediately.
4. Call `experiment_capabilities` before every new experiment session.

The public Site and execution authority are separate boundaries. Anonymous
visitors may view the Site, but every stateful MCP tool requires the Sites
authenticated user ID or a valid resource-bound OAuth bearer token. ChatGPT
MCP access is restricted to exactly one distinct configured Sites owner.
OAuth clients must resolve to that same owner through the immutable linked
GitHub subject. A second identity fails closed because provider credentials and
budgets are shared by the deployment; D1 reads and writes remain owner-scoped.
Multiple MCP clients for the same owner are supported.

## First verification prompt

Use this prompt after all intended provider credentials have been connected:

```text
GPU Controlのexperiment_capabilitiesを呼び出して、Modal、RunPod、Kaggle、
Hugging Faceについて、configured、enabled、blocker、予算・quotaの見える範囲、
利用可能な登録済みworkloadを表にしてください。さらにowner_selected_trainingの
ready_to_prepareとblockerを報告してください。
ソース実装の有無と現在のMCP release/admission状態を混同しないでください。

まだ実験は開始しないでください。秘密値を表示せず、各ルートの最新応答だけを
根拠にしてください。Railway、Vercel、Neon、外部PostgreSQLを実行経路として
推測で追加しないでください。
```

For a registered workload, use current capabilities for that exact provider
and workload. For a GitHub source, use the provider-specific response from
`training_preview` or `training_prepare`; the general
`owner_selected_training` capability describes the Modal lane and does not
prove that an owner-selected Kaggle or Hugging Face lane is executable.

For an owner-selected Kaggle plan, `executable=false` means the provider has
not yet been checked; it does not by itself forbid the submit preflight. When
the current owner requested the run, `submission_preflight_available=true`,
`training_submit` is listed, and no blocker is present, submit the exact plan.
Submit rechecks free quota, account permissions, admission and budget before
starting work; it may still refuse the run. If the action is absent or a
blocker is present, do not submit. For other lanes, follow their own live plan
and action list. Never treat preparation as a completed GPU run, silently
substitute a fixed workload, or fall back to a paid provider.

### Quick start from an ordinary ChatGPT conversation

実験結果を別の会話で確認するには、接続済みの **GPU Control — ChatGPT実験管理**
を選び、次のように依頼します。

> Hugging Faceの「ZeroGPU tensor verification」で結果が保存された実験を見せて。計算結果、GPUで確認できた処理、終了コード、解放状況を短く。新しい実験は開始しないで。

同名の試行が複数ある場合、エージェントは `training_list` の `result_available`、
リポジトリ、コミット、プロバイダー、実行ファイルと実行時刻を照合します。
実行IDや登録IDをユーザーに入力させる必要はありません。

> GPU Controlで前の二段射影の保存結果だけ見せて。計算結果、GPUで確認できた演算、解放状況を3行で。新しい実行、再送、外部サービスへの照会はしないで。

一覧だけで分かる場合はそのまま回答します。数値の詳細が必要なら、エージェントは
該当する1件の `training_status` に `saved_only=true` を指定します。本人の保存記録だけを
読み、外部への通信、送信処理の進行、削除、解放の再確認は行いません。数値・真偽値以外など
要約から省いた項目数は `metrics.omitted_values` に含みます。SHA-256は保存時の元ファイルの
記録です。未送信計画は対象外で、結果が未保存でも実験をやり直しません。通常の状態照会と
同じ認可が必要で、クライアントの確認画面が表示される場合があります。旧クライアントで
この引数が見つからなければ、保存結果だけを求められた場合は一覧の範囲で回答します。

> GPU Controlで、さっきのRunPod評価は実行された？ 実験一覧だけで、送信した記録、まだ有効な計画、未送信で期限切れになった計画を区別して。実行や再送はしないで。

`training_list` は実行を試みた履歴を `runs`、有効な未送信計画を `prepared_plans` に分けます。
直近24時間に未送信で失効した計画があれば、最新5件までを `expired_unsent_plans` で確認できます。
失効が証明するのはその計画が未送信だったことだけです。同じファイルを別の計画で実行した
可能性があるので、ほかの記録も照合します。一覧に該当項目がない場合は断定できません。
失効した計画の送信や承認の引き継ぎはできません。履歴確認のために新しい計画は作りません。

別のチャットで準備済みの計画を引き継ぐ場合は、例えば次のように依頼できます。

> さっき準備したRunPodのA40評価の条件を見せて。ファイル、料金、期限を確認したい。まだ送信しないで。

エージェントは一覧の有効な未送信計画を照合し、該当する計画が一つなら、
元の応答が手元にない場合に限り `training_status(run_id, resume_prepared=true)` で
再取得します。RunPodでは料金と空き状況も読み取ります。計画の作り直し、期限の延長、
実行や予算予約は行いません。別のチャットが先に送信した場合は一覧に戻ります。
条件だけを尋ねた場合は照会で止めます。RunPodの送信には、その計画の本人承認が必要です。
この指定は他の照会オプションと併用できません。

承認済みの実験を進行させる通常の `training_status` は、プロバイダーへの問い合わせ、
準備済みデータの送信や費用発生を伴う場合があります。保存済みの結果を見るだけなら
`saved_only=true` を使います。解放を明示的に再確認する場合だけ、次の手順を使います。

<a id="kaggle-release"></a>

> 前にKaggleで成功した実験のGPU予約が解放されたか確認して。未確定の送信はそのままにして、実験は再送しないで。

本人の成功結果があり解放が未確認なら、制御処理の費用枠を確認してから
`training_status(run_id, reconcile_kaggle_cleanup=true)` で同じ実験を1回だけ照合します。
ZeroGPUの再確認には `reconcile_hf_cleanup=true` を使います。どの指定も併用できません。
Kaggleは非公開NotebookのVersion 1、制御用Sandboxの停止、本人のGPU予約時間ゼロを確認し、
照合日時と範囲を保存します。別の実験で予約がある場合や値が得られない場合は未確認です。
保存データの削除、最終料金、全処理のGPU使用は判定に含みません。

> Kaggleの未確定の送信について、保存された履歴だけで、入力データの受け付け、Notebookの受け付け、GPU実行と解放のどこまで分かるか教えて。再送しないで。

履歴では `repository`、`commit`、`provider`、`task` と `entrypoint` を照合します。
同じコミットで複数のファイルを使えるため、ファイル名がない過去の記録から一致を推定しません。

明示的に別の評価を依頼された場合に限り、Kaggleの `independent_evaluation_only` に
記載された別リポジトリのファイルを準備できます。通常は事前選択した1件のみです。
`mode=verified_continuation` が表示される間は、前の結果の保存を確認してから
本人が新しく指定した別の評価を1件ずつ準備できます。未確定の学習とは
コミット・タスク・ファイルも異なる必要があります。無料GPUを120秒、追加パッケージと
外部入力なし、出力は `metrics.json` のみです。確認時に準備用のModal付与枠も照合します。
既存学習の再送、結果の流用、費用予約の解放は行いません。

`KAGGLE_PREVIOUS_SEND_UNCONFIRMED` の場合は `training_list` だけを使います。
保留が複数ある場合は `machine_state.kaggle_recoveries` から対象の
`run_id` に一致する記録を探します。`kaggle_recovery` は最初の1件です。
保留の一覧は最大50件で、続きがある場合は `kaggle_recoveries_truncated=true` です。
一覧に対象がない場合や照合できない場合も未確認として扱います。
Datasetのバージョンと送信処理の停止が記録されていても、Notebookの受付、
GPU実行、解放はそれぞれ未確認です。この記録だけで再認証を求めたり、
別の実行を作ったりしません。

[実際の確認結果](acceptance/2026-12-26-owner-zerogpu.md)も参照してください。

新しいソースでは、所有者がGitHub Appで許可したリポジトリと目的を指定します。

> GPU Controlで、私の owner/repository のモデルを無料GPUで評価できるか確認して。使える経路と足りない条件だけ教えて。まだ実行しないで。

新しい実験を依頼する場合の例です。実行確認が表示されたら、対象ファイルと金額を確認し、今回だけ許可します。

> GPU Controlで、私の owner/repository にある examples/eval.py をHugging Face ZeroGPUで1回だけ評価して。30秒、追加パッケージなし、出力はmetrics.jsonだけ。GPU料金・追加請求は0ドル、準備と通信はModal付与枠の0.10ドルまで。利用できなければ理由を教えて。結果と解放状況を4行で。

対象はPython 3.12の標準ライブラリと専用の `tensor_client` を使う短い評価です。
エージェントは `experiment_capabilities` の `owner_selected_repository.max_runtime_seconds` を確認します。
`live_checks_required` の場合、現在の無料評価は最大30秒です。60秒は別の条件で許可できる上限です。
30秒を超える依頼は自動で短縮しません。無料枠と利用条件は送信時に再確認します。
エージェントが `training_register` でコミットを固定し、
`training_prepare` に `provider=huggingface_space` と `evaluation_entrypoint` を渡します。
サーバーが評価設定と依存パッケージなしの宣言を補います。一般のPyTorch学習や
既存checkpointの読み込みにはこの省略形を使えません。付与枠の確認が切れた場合も、
以前の結果は「GPU Controlで前の owner_tensor_projection の結果を4行で見せて。再実行しないで」で確認できます。

### リポジトリ内のCUDA評価ファイルを指定する

> GPU Controlで、登録済みの Unjuno/gpu-control の examples/owner_cuda_evaluation.py
> をRunPodで120秒、上限1ドルの条件で見積もって。実行も計画の保存もしないで。

エージェントは該当する登録を探し、`training_preview` に相対パスを
`evaluation_entrypoint` として渡します。GitHubへの書き込みはありません。
KaggleはPython 3.13、RunPodはPython 3.12で、標準ライブラリとCUDAドライバだけを
使う評価向けです。どちらも120〜3000秒の指定が必要です。GPU費用の上限はKaggleで
0、RunPodで1〜1,000,000マイクロドルです。別途、準備処理の費用確認が必要です。
追加の依存関係、引数、入力checkpointがある場合は通常のmanifestとlockを使います。

`stage_image_matches=false` のときは管理者が準備環境を照合します。
Kaggleの送信が未確定なら既存の履歴だけを調べます。RunPodの見積もりからは
実行できません。対応ワーカー、課金上限の証拠、個別の計画への承認が必要です。

見積もりで `prepare_effect=save_estimate_only` が返ったら、実行の承認は不要です。
下書きの保存を明示的に希望した場合だけ、エージェントが保存します。
キューや処理中の件数と、ワーカーの状態は別々に表示します。
[GPUの空き待ち](https://docs.runpod.io/serverless/troubleshooting)（`throttled`）や
初期化中のワーカーは、処理中の実験数に加えません。

### RunPodの結果と解放を確認する

> さっきのRunPod実験の結果と、ワーカー停止、一時入力の削除を確認して。再実行はしないで。

エージェントは履歴から同じ実験を選び、`training_status` を使います。
`RUNPOD_IDLE_RECHECK` の場合は `next_check_at` まで待ち、同じ実験を再照会します。
ジョブの終了を照合し、キュー、処理中のジョブ、[一覧内の稼働ワーカー数](https://docs.runpod.io/api-reference-v2/serverless/list-serverless-endpoint-workers)
がすべてゼロの状態を6秒以上、300秒以内の間隔で2回確認してから、
一時的なソースと依存ファイルだけを削除します。成果物は残ります。
[RunPodの状態定義](https://docs.runpod.io/serverless/workers/overview#worker-states)に従い、
`Idle`、`Throttled`、`Initializing` は停止中として扱います。ジョブが終わった後も
料金が発生する待機時間中は `Running` です。`Unhealthy` は再試行の可能性があるため、
解放を確定しません。空き待ちや初期化中は新規送信も止めます。
停止中の `Idle` から新規送信する場合には、現行の設定バージョンとの一致も必要です。
`RUNPOD_RELEASE_UNVERIFIED` は解放未確認、`RUNPOD_INPUT_CLEANUP_PENDING` は
計算資源の解放確認後に一時入力の削除確認が残っている状態です。
[非同期の結果保持期間](https://docs.runpod.io/serverless/endpoints/send-requests)
が過ぎても、保存した結果と終了記録を元のジョブに照合できれば確認を続けられます。
該当ジョブの記録がない場合、404や空のキューだけでは解放を確定しません。

`cleanup_state=confirmed` の範囲はRunPodの計算資源と一時入力です。
実GPUの使用、Modal Volumeの残存、最終料金はそれぞれ別に確認します。
この確認機能によって実行受付や課金上限は変わりません。

Use `training_register` to pin a new source when registration is requested.
For a previously registered source, take the matching ID from `training_list`.
If registration is outside a read-only request, report the missing registration.
Never choose a different branch or a paid fallback silently. ZeroGPU accepts
short restricted tensor evaluations and needs current release and quota
checks. With `estimate_only=true`, do not ask for approval or submit a job.
An ambiguous Kaggle dispatch stays on its original run.

Attach **GPU Control — ChatGPT実験管理** to the conversation, then ask:

```text
GPU Controlのexperiment_capabilitiesを確認して、今このアカウントで実行可能な
GPU workloadと、私のGitHubソースからの学習機能の状態を教えてください。
まだ実験は開始しないでください。
```

For a run, state the goal, GitHub repository if applicable, and that you want
the agent to execute it. The agent should choose from live capabilities, keep
plan/run IDs internally, and carry the instruction through prepare, submit,
monitoring, result verification, and cleanup. If the route is disabled, it must
report that blocker directly. Never paste provider API keys into chat.

Public visibility does not grant public execution access. Execution must be
bound to your authenticated ChatGPT identity; provider credentials and budgets
remain server-side. The current candidate still needs its protected release
gates and live identity-isolation verification before owner-selected training
can be described as available.

For a real run, name a registered workload or give ChatGPT the GitHub
repository and intended provider. The agent checks the corresponding live
plan and its allowed actions before submitting. It keeps registration/run IDs and retry
keys internally. See the client-neutral [conversation prompt and connection
guide](../sites/gpu-control-sites/MCP_CLIENTS.md#use-it-from-a-conversation) for a copyable repository
request that also works in another authenticated compatible MCP client.

When the instruction already requests execution, it covers one complete
`prepare -> submit -> status/log polling -> result -> cleanup` lifecycle. The
assistant must not split that lifecycle into repeated conversational questions.
The current advertised capabilities still decide whether the requested route
is available; source code or an open PR is not release evidence. The server
binds the write to one exact owner-bound, short-lived plan and enforces provider
budgets, replay prevention and cleanup before replacement.

Repository-aware ChatGPT/Codex agents should load the shared project skill at
`.cursor/skills/gpu-control-operator/SKILL.md`. It provides the canonical
provider-selection, idempotent recovery, monitoring, artifact-verification and
completion-report workflow. Its examples never grant authority and its plan
values must always come from the current MCP response.

## Provider configuration inventory

Secret values belong only in their named hosted secret stores. Never put them
in Git, chat messages, screenshots, local committed `.env` files, D1, R2, logs,
plan JSON or result JSON.

### Modal fixed CPU route

Sites runtime configuration:

- `MODAL_API_URL`
- `MODAL_PROXY_TOKEN_ID` (secret)
- `MODAL_PROXY_TOKEN_SECRET` (secret)
- `MODAL_WORKLOAD_IMAGE_FINGERPRINT`
- `CPU_WORKLOAD_ADMISSION_ENABLED`

The D1 policy is independent of Modal account billing. Both must remain within
the operator-approved ceiling. Credits are not a guarantee of zero charges.

The fixed Modal GPU route additionally uses
`MODAL_GPU_WORKLOAD_ADMISSION_ENABLED` and a short-lived secret
`MODAL_GPU_ACCOUNT_EVIDENCE_JSON`. The evidence records the actual outer Modal
Workspace usage limit, current credit/charge totals and pinned T4 price. The D1 provider policy shares a $30 monthly reservation limit across
Modal routes with a $1 per-run maximum. Check the current plan for stricter
workload limits and the account for independent billing restrictions.
A reservation is not a provider-enforced spending cap.

### Kaggle and Hugging Face adapter

Modal secret `gpu-control-worker` contains only provider credentials needed by
the fixed adapter, such as:

- `KAGGLE_API_TOKEN`
- `HF_ARTIFACT_WRITE_TOKEN`
- `HF_SPACE_READ_TOKEN`
- `RUNPOD_API_KEY` (one endpoint only; `api.runpod.ai` Read/Write, no REST or
  GraphQL permissions)

Modal secret `gpu-control-provider-adapter-auth` contains:

- `PROVIDER_ADAPTER_KEY_ID`
- `PROVIDER_ADAPTER_HMAC_KEY_B64`

Sites contains the matching adapter transport settings:

- `PROVIDER_ADAPTER_URL`
- `PROVIDER_ADAPTER_KEY_ID`
- `PROVIDER_ADAPTER_HMAC_KEY_B64` (secret)
- `PROVIDER_ADAPTER_PROXY_TOKEN_ID` (secret)
- `PROVIDER_ADAPTER_PROXY_TOKEN_SECRET` (secret)

The adapter requires Modal proxy authentication and a second HMAC envelope.
Every envelope binds the authenticated owner, tool and exact arguments to a
short expiry and nonce. D1 remains the authoritative plan and run store.
The Worker also pins the adapter to
`unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run`.
Another otherwise valid `*.modal.run` origin is rejected before proxy
credentials are attached.

### Adapter release checks for owner repositories

After deploying the reviewed adapter commit with `prepare_provider_deploy.py`,
compare its three reported build values with the existing Sites settings.
The API and training worker must agree on the image for both
`OWNER_KAGGLE_STAGE_IMAGE_ID` and `OWNER_RUNPOD_STAGE_IMAGE_ID`.
`OWNER_HF_ADAPTER_COMMIT` must reference the same release. An update does
not modify earlier plans, release a reservation, or grant admission. Verify
both `stage_image_matches` fields in a fresh authenticated capabilities
response. A missing comparison is unknown. Verify the private Space revision
separately. Do not edit the image recorded in an existing job.

For a standalone RunPod evaluation, record `standalone_cuda_worker_digest`
in the reviewed funding evidence only after testing the empty-wheel contract
on the exact pinned worker. Without that match, the result stays an estimate.
The existing per-job cost proof and explicit owner approval remain mandatory.

### RunPod dependency transfers

The preview field `dependency_transfer` distinguishes the size of a package
lock from the size of the wheels it selects. Ordinary plans allow 1 GiB per
wheel and 2 GiB combined. Resolution checks declared sizes before fetching
package bodies. A recorded `RUNPOD_DEPENDENCY_SIZE_EXCEEDED` means the CPU
stage stopped before GPU submission. Its CPU reservation remains in the
ledger. A lost stop or cleanup observation remains uncertain.

When available, `dependency_transfer.public_metadata` compares exact
package versions and SHA-256 pins with a local index of public Linux x86-64
CPython 3.12 wheels. The lookup sends no package names to an external
service. Report `estimated_total_bytes` only for a complete match. If it is
null, `matched_bytes` is a subtotal. Missing metadata means unknown size.
If `estimated_over_limit` is true, warn the owner before recommending any
paid step. Do not change dependencies, providers or capacity to make it fit.
`wheelhouse_bytes` remains unknown until verified separately, except for
an evaluation with no additional packages. This estimate cannot grant
permission or increase the approved limits.

Migration 0084 adds separate receipts for a possible 4 GiB transfer. The
operator must verify the exact worker, including sufficient scratch space and
the costs of upload and retrieval, before recording both
`large_input_worker_digest` and `wheelhouse_limit_bytes=4294967296` in
the reviewed cost evidence. The owner must approve the resulting paid plan.
The new worker and both input ledgers must support the profile. A successful
migration alone does not grant it. Source, inline payload and result limits
stay unchanged. Existing plans and partial uploads keep their original limits.

### RunPod

Sites configuration is separate from every other provider. The RunPod API key
is deliberately not a Sites secret; it is injected only into the private Modal
provider adapter from `gpu-control-worker`:

- `RUNPOD_WORKLOAD_IMAGE`
- `RUNPOD_WORKLOAD_SOURCE_SHA`
- `RUNPOD_SERVERLESS_ENDPOINT_ID`
- `RUNPOD_SERVERLESS_GPU_POOL_ID`
- `RUNPOD_SERVERLESS_HOURLY_PRICE_USD` (fail-closed maximum hourly price,
  never treated as current provider price evidence; use a fixed six-decimal
  USD value such as `0.580000`)
- `RUNPOD_GPU_ID` (displayed exact GPU identity)
- `RUNPOD_ACCOUNT_SCOPE_ID` (secret or protected configuration)
- `RUNPOD_ACCOUNT_SCOPE_HMAC_KEY_B64` (secret)
- `RUNPOD_STATE_KEY_B64` (secret)
- `RUNPOD_WORKLOAD_ADMISSION_ENABLED`
- `RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED`

The RunPod key is restricted to `api.runpod.ai` Read/Write for the one
registered endpoint only. It has no REST, GraphQL, Pod, billing, account,
secret, authentication, catalog, volume, or endpoint-management access.

Creating an API key is not sufficient to enable RunPod. The Worker requires the
registered immutable Serverless image, exact queue endpoint (`min=0`, `max=1`,
five-second idle timeout, one GPU, no ports or volumes, 30-second maximum timeout),
a fresh REST v2 Catalog `price.serverless` at or below the configured maximum,
one-use plan authorization, D1 account lease, paid admission and authenticated
completion transport. Both prepare and submit fail closed unless admission and
the live completion transport gate are enabled. Provider configuration alone
must fail closed.

## Rotation procedure

Rotate one trust boundary at a time. Do not rotate a provider credential and
the Sites-to-adapter HMAC in the same unobserved change.

1. Close the affected provider's admission flag.
2. Confirm there is no active or cleanup-pending run for that provider.
3. Create the replacement credential at the provider.
4. Update only the matching hosted secret.
5. Deploy or restart only the affected adapter when required.
6. Run `experiment_capabilities`; perform a non-executing authenticated health
   check when the provider supports one.
7. Revoke the old credential.
8. Re-read capabilities and provider inventory.
9. Reopen admission only after a separately approved bounded canary.

For HMAC rotation, update the Modal adapter secret and Sites secret as one
controlled maintenance operation while adapter-backed admission is closed.
There is no intentional dual-key grace period.

## Disable or remove a provider

Disabling a provider must be reversible and must preserve historical D1/R2
records.

1. Set its admission flag to false or remove the minimum credential required by
   its configuration predicate.
2. Confirm `experiment_capabilities` reports `enabled=false` and a concrete
   blocker.
3. Reconcile every active or uncertain provider resource and record cleanup.
4. Revoke the provider credential after cleanup.
5. Remove the corresponding hosted secret values.
6. Do not delete D1 plans, runs, authorization, budget or cleanup evidence.

Removing Kaggle or Hugging Face does not require removing the other provider.
Their provider credentials and D1 free policies are separate. Removing the
shared Modal adapter transport disables both adapter-backed routes, so use that
only for an emergency stop or complete adapter retirement.

## Connect another client for the same owner

Connect another ChatGPT conversation or compatible MCP client using the same
owner identity. A different human or ChatGPT account is not supported by this
deployment: do not add another ID to `GPU_CONTROL_ALLOWED_USER_IDS`. That
setting fails closed when it contains more than one distinct identity. Supporting
multiple people requires separate provider credentials and independently
enforced budgets for each owner first.

## Emergency stop

When cost, credential exposure, ambiguous provider state or cleanup failure is
suspected:

1. close the affected admission flag;
2. do not retry an ambiguous create request;
3. inventory provider resources directly in the provider account;
4. terminate only the exact resource bound to the persisted run;
5. record cleanup or uncertainty in D1;
6. revoke the affected credential;
7. keep admission closed until recovery and a fresh bounded canary pass.

Never bypass a blocked route with SSH, Jupyter, public ports, arbitrary shell
execution, unrestricted networking, a different provider, or a higher budget.

## Acceptance required before calling the system complete

For each enabled provider, retain evidence of:

- authenticated ChatGPT tool discovery;
- owner-bound prepare and exact one-use confirmation;
- provider-side resource identity;
- bounded execution under the provider-specific cost policy;
- status and terminal result validation;
- artifact digest verification when artifacts exist;
- cancellation behavior or an explicit unsupported-cancellation state;
- exact cleanup and absence of leaked resources;
- successful retry/recovery behavior for an intentionally lost response;
- secret non-disclosure in model-visible output and logs.

Passing tests, a health endpoint, a successful deployment, or a configured API
key proves only that layer. It does not prove an end-to-end provider route.

## One instruction means one complete run

When the owner says to execute a registered workload, that one instruction
authorizes the bounded lifecycle for the prepared plan that matches it:
`prepare -> submit -> monitor -> result -> cleanup`. Do not ask the owner to
repeat "run this plan once" after `prepare`. The connected MCP client may still
show its own native write-action approval UI; that is distinct from an
additional conversational confirmation.

Provider credentials are long-lived, least-privilege runtime configuration and
are reused across runs. Do not create or rotate them per experiment. Credential
rotation, deletion, privilege expansion, or a budget increase is a separate
administrative action and still requires immediate notice before it is done.

## Owner training with MAP-44M

Attach **GPU Control — ChatGPT実験管理** to a new ChatGPT conversation.
In Chat, use the plugin page's **Try in chat** button. In Work, use the
composer's **Plugins** menu. Start with a read-only `training_list` call. An
owner-scoped response confirms the ChatGPT Sites identity. Do not ask for a
Modal login for ordinary runs: provider credentials are held by the server-side
adapter and are separate from the Sites owner session. If the tool is
unavailable or reports an authentication error, diagnose that exact MCP
connection before changing provider credentials.

For the legacy Modal MAP route, register with `training_register` using only
`{"repository":"unjuno/model-as-a-paper"}`. For Kaggle or Hugging Face, pass the explicitly requested `provider` during registration and preparation; registration then pins the current default branch unless the user chose a commit or branch. The server supplies its
configured, reviewed commit. For this repository, the server defaults to
dataset `papers`, run name `map44m`, and a maximum of 100,000 steps; optional
`dataset`, `run_name`, and `steps` values can be supplied at registration.
The server fixes the reviewed source/image, Modal L4 profile, and private
Volumes. Registration does not start training. Preview or prepare using only
the returned `registration_id`; the server supplies the fixed 120-second
runtime, $0.25 per-run ceiling, and prepare idempotency key. If `training_list`
shows multiple execution profiles, include the selected `execution_spec_id`.
The explicit commit, runtime, budget, and idempotency-key inputs remain
available for compatibility. The plan exposes the resolved GPU, dataset, run
name, step ceiling, runtime, and estimated cost. When the user requests
execution, submit that exact plan.
`training_submit` is the one billable write action. For MAP-44M and
owner-selected GitHub training, call it with the exact plan after the user has
requested execution. The connected MCP client's native write confirmation is
the per-run checkpoint; do not add a separate Site authorization page or ask
the user to repeat the request. The Worker records short-lived evidence against
the authenticated owner, exact plan fingerprint, current control-plane commit,
source/image, Modal function, runtime, and budget, then consumes it with the
dispatch reservation. Each compatible client's policy must permit the write
tool. Authentication grants access to the shared control plane but is not
itself a spend approval. Continue monitoring the same run after submission;
do not resubmit after an ambiguous response.

After submission, preserve the run ID. Use it to check status or request
cancellation. If the submit response is interrupted, check that run before
starting another. After success, retrieve and verify the checkpoint with an
authenticated client that can assemble the ranges and compare SHA-256.

## Connecting owner repositories on GitHub

The authenticated Sites owner can use a read-only GitHub App installation.
Choose **All repositories** to cover its current and future public and private
repositories, or keep a narrower selected-repository scope. The App must have
only Contents: read and Metadata: read permissions. Set
`GITHUB_APP_OWNER_LOGIN` to the exact login authorized to install the App; this
setting is checked against the live installation account, not accepted as a
credential. The App's private key is held in Sites secret storage. GitHub App
installation tokens are minted with read-only permissions and scoped to one
repository per source read. Repositories are listed live from the installation,
so newly added repos in an All repositories installation are visible without
relinking. Never put any GitHub token, private key, or installation token in
ChatGPT, a training container, repository files, or logs.

In ChatGPT, call `github_connection_status`. If disconnected, call
`github_connection_start`; the server resolves the configured account's
existing App installation and binds it to the authenticated Sites owner
without another GitHub user OAuth login. If no exact, active installation with
the required read-only permissions is found, the call reports that reason and
does not fall back to another account. Then call `github_repositories` to verify
the visible repositories and `training_register` with the repository name. The
server pins
the current default-branch commit and creates the registration ID; the user
does not need to find a commit or create an ID. For a run request, continue
directly to `training_prepare`, which validates `.gpu-control/experiment.json`,
its lockfile, and the current runtime, GPU, quote, and budget in one call. Use
`training_inspect` only for a detailed diagnostic or when the user asks to
inspect without running. A per-request token is limited to that single
repository and is not returned to the client.

Example manifest:

```json
{
  "schema_version": 1,
  "task": "train",
  "entrypoint": "src/train.py",
  "python_version": "3.12",
  "dependencies_lock": "requirements.lock",
  "gpu_profiles": ["T4"],
  "outputs": ["checkpoints", "metrics.json"]
}
```

For custom training, write a JSON object of scalar metrics to
`$GPU_CONTROL_CHECKPOINT_DIR/metrics.json`. Declare `metrics.json` in
`outputs`; after completion the bounded values and SHA-256 are returned with
`training_status`. Keep the checkpoint at
`$GPU_CONTROL_CHECKPOINT_DIR/checkpoint.pt`; retrieve it through
`training_checkpoint` in verified chunks. Additional files are exposed only
when listed as an exact relative path under
`artifacts/` (for example, `artifacts/eval/predictions.json`). The completed
status returns each artifact's ID, path, size, and SHA-256; call
`training_artifact` with that ID to retrieve bounded chunks and verify the
assembled file hash. Each declared artifact is limited to 256 MiB and all
declared artifacts together to 512 MiB.

The separate trusted CPU source stager is the only component that receives a
short-lived, selected-repository read token. Its outbound TLS destinations are
limited to `github.com`, `pypi.org`, and `files.pythonhosted.org` for commit and
hash-pinned wheel retrieval. It does not execute repository code. The Modal
domain allowlist is a beta control: DNS itself is unrestricted, and SNI-based
domain filtering does not prevent domain fronting. The training GPU Sandbox
has all network egress blocked and never receives the GitHub token.

The stager selects compatible, hash-pinned wheels from PyPI and streams each
directly into the run-scoped source Volume, enforcing a 4 GiB total wheelhouse
limit without a second local wheel copy. Repository Git objects and extracted
source use additional space and do not share this wheel limit. A 220-second
download deadline runs inside the 600-second staging Sandbox. The staging and
GPU image platform tags must be independently verified to match before this
lane is enabled; large CUDA dependency transfer, Volume persistence and GPU
installation still need real end-to-end checks.

The runtime image builder bounds its Git installation function to one CPU,
1 GiB and 180 seconds. This bound does not apply to the preceding base-image
build, subsequent image layers, storage or control-plane charges; it is not a
whole-build monetary ceiling.

The Modal provider adapter must be deployed with the SDK pinned in
`sites/gpu-control-sites/modal/requirements-provider-deploy.txt` (currently
`modal==1.6.4`). SDK 1.5.5 cannot accept the explicit `runtime="gvisor"`
Sandbox setting and fails before creating the Sandbox. The deploy SDK version
is independent of the SDK previously used to build the fixed runtime image.
Use `prepare_provider_deploy.py --commit <reviewed-full-sha>` to build a local
snapshot containing only committed allowlisted provider files. After the
release gates pass, the same helper with `--execute` checks the SDK and
Workspace and deploys that snapshot to the existing `main` adapter. The helper
does not itself approve or enable an experiment.

The `training_inspect` tool validates the manifest and returns structured
compatibility checks. Check [dated acceptance](STATUS.md) and live admission
for every new plan. A fixed RunPod canary cannot authorize owner code. For owner-selected
training, the Worker keeps an owner-scoped dispatch lease until a terminal
provider status explicitly confirms cleanup. A lost submit response,
`uncertain` result, or pending cleanup keeps that lease; the agent must recover
the same run with `training_status`, except for an isolated unobserved
Kaggle send. In that case read `training_list` only. Old status/result
calls also return the saved evidence without contacting the adapter.
An operator needs independent evidence for the exact Notebook, owner and
version before reviewing a change to the isolation. Never infer this from
the Dataset version, clear the reservation or replay the submission.
Only an explicitly isolated unresolved Kaggle lease permits unrelated
work on another provider under the reviewed policy.

When the route is released, a user who explicitly asks to run may use ordinary
chat language such as “Run one small GPU experiment from my
`owner/repository` source and show me the result.” The agent prepares the
owner-bound registration with server defaults, then submits the exact returned
plan. The connected client's native write confirmation binds the selected
commit, GPU, runtime, and cost ceiling once; there is no per-run Modal login or
separate browser confirmation. The agent then polls the same run and verifies
cleanup and artifacts. Until the route reports ready and admission is enabled,
do not claim that prompt can start compute.

## Credential inventory for the operator

Keep one current credential per role and trust boundary. Never paste values in
chat, a deployment log or Git. Provider display names can repeat. Identify
a credential using the provider's management UI, intended scope, creation date,
deployment record and usage before retiring it.

| Service | Role | Where to check |
| --- | --- | --- |
| RunPod | Registered canary, owner repository endpoint, catalog reads | Sites secrets `RUNPOD_API_KEY`, `RUNPOD_OWNER_API_KEY`, `RUNPOD_READ_API_KEY` respectively |
| Modal | Control service and provider adapter | Sites `MODAL_PROXY_TOKEN_*` and `PROVIDER_ADAPTER_PROXY_TOKEN_*` respectively. Workspace deployment tokens are separate. |
| Kaggle | Provider adapter and isolated control operations | Modal `KAGGLE_API_TOKEN`. Check named read-only secrets separately. Keep temporary sender credentials out of repository code. |
| Hugging Face | Private artifact upload, download, registered Space, owner evaluation | Modal `HF_ARTIFACT_WRITE_TOKEN`, `HF_ARTIFACT_READ_TOKEN`, `HF_SPACE_READ_TOKEN` and the dedicated owner evaluation secret's `HF_TOKEN` respectively |

Use the provider dashboard to check expiration before a run. Rotate one role
at a time. Test the replacement using a read-only operation on the intended
resource. For RunPod owner experiments use training_preview, check endpoint
access, owner_endpoint_queue and pool observation separately. An empty
queue does not prove a previous job was never submitted or that resources
were released. Reconcile the original run before any retry. Never submit a paid job to test
authentication. Disable the old key first where reversible. Verify access
again before permanent removal. Preserve ambiguous duplicates until the
active reference can be identified. Keep signing, encryption and state keys
separate from provider API keys.

### 未確定のKaggle学習と独立した評価

管理者は以前の学習の指紋を固定したまま、別の明示依頼に限って
`OWNER_KAGGLE_INDEPENDENT_EVALUATION` をSitesに設定できます。
値は `previous`（保留中のrun）、`repository`（小文字）、`commit`（完全なSHA）、
`entrypoint`、`runtime_seconds`（120）、`until`（24時間以内のUTCのUnix秒）だけを含む
非公開のJSONです。チャットに値を入力する必要はありません。これは事前選択であり、
実行には本人の正確な計画、通常の予算確認・権限確認・無料枠確認が必要です。

通常は送信権を取得した時点で、別の評価の受付も止まります。以前の送信処理が
Modalのマウント検査で停止した場合に限り、管理者は次の手順で他の実験を分離できます。

1. 即時再送を止め、本人の保存済み履歴と専用制御コンテナ3個の終了を照合します。
   入力検査時の終了コード80と同じ送信処理の `validate` 記録、元のイメージ、
   コミット、送信内容の対応を確認します。HTTPエラーやNotebook一覧だけでは判断しません。
2. 管理者が `OWNER_KAGGLE_VALIDATION_STOP` に照合結果を非公開で保存します。
   `run`、`fingerprint`、`image`、`sandbox`、`observed_at`、`exit_code` を使用します。
   MCPの入力では変更できません。制御処理の停止はGPUの解放を証明しません。
3. 同じ所有者の別の評価は修正済みのイメージ、別コミット、別ファイル、個別の新規計画で
   実行します。通常はここで新しい送信の受付を止めます。
   元の学習・評価の再送や費用予約の解放は行いません。
   状態が後から変わった場合は、DBの実行権取得時に検査し直します。

### 別の無料評価を続ける場合

管理者は対象の評価が成功してから、所有者の同意の範囲で
`OWNER_KAGGLE_EVALUATION_WINDOW` を非公開のSites設定に登録できます。
値は `previous`（元の未確定の学習）、`completed`（完了した独立評価）、
`issued_at`（発行日時）、`until`（終了日時）の4項目だけを持つJSONです。
日時はUTCのUnix秒で、発行から最長24時間です。自動更新はありません。
通常の事前選択と同時には使えません。新しい設定がない場合は従来の制限が残ります。
チャットから設定を作成・延長することはできません。

前提は、元の学習の固定指紋、入力検査で終了した記録、制御処理停止の照合が有効なことです。
新しい送信ごとに、非公開の入力とNotebookのバージョン1、制御処理3件の停止、
正常終了と保存済みの指標を再確認します。先に送信済みのリポジトリ・コミット・
ファイルの組合せは再利用できません。応答が途切れた場合はその実験の履歴を照合します。
前のGPUの解放状態、費用予約はそのまま残ります。新しい実験には別途、本人の実行指示、
正確な計画、無料枠と制御費の確認が必要です。追加パッケージ、チェックポイントと
有料GPUへの切り替えは使用できません。

## Owner-selected RunPod with a prepaid balance

Use the private owner connection and `training_preview`. Ordinary calls
keep the per-job path. A catalog estimate cannot start a worker.
When the owner explicitly accepts losing up to the entire existing
balance, `prepaid_option` can offer a second, one-use plan. This requires
a recent operator record for that account, repository, commit, entrypoint,
manifest and lock digests, endpoint, GPU, worker image, stage image, rate,
duration and current prepaid amount. No outstanding commitments, postpaid
billing, paid fallback or automatic top-up are permitted. Preparation and
control must fit the verified included Modal credits with margin.

The read-only preview can explain an expired review without disclosing the
previous balance or a private evidence record. For
`operator_review_required=price_review_expired` refresh the device and
hourly price first. For `prepaid_review_expired` the selected source matched
a previous review, but its account checks have expired. The operator needs
fresh [prepaid balance and Auto-pay evidence](https://docs.runpod.io/accounts-billing/billing),
no outstanding commitments and current staging coverage. These outcomes
do not require a new API key. Neither response allows a paid submission.
Check existing runs before a new preview. Keep the exact paid confirmation
for the newly prepared plan.

Pass `runpod_prepaid_exposure_microusd` from that preview only in
`training_prepare`, alongside the compute reservation ceiling
`max_cost_microusd`. Tell the owner both amounts. The reservation limits
the accepted estimate. [RunPod bills worker time, including failed attempts](https://www.runpod.io/blog/failed-requests-real-charges-how-runpod-serverless-billing-works-when-workers-fail)
and can retry queue jobs. This plan exposes the full stated balance.
Get explicit approval for the returned plan. Use `training_submit` once.
Read the same run with `training_status` until result and cleanup are
separately confirmed. If a client lacks the extra field, refresh the tool
list. Never replace a strict per-job limit with this option.

For Kaggle, `provider_session_state` distinguishes waiting, running and
terminal notebook states. [Kaggle maps NvidiaTeslaT4 to a T4 × 2 machine](https://github.com/Kaggle/kaggle-cli/blob/main/skills/references/kernels.md).
The requested GPU count, machine size and observed use are independent.
A terminal receipt and a retained result do not imply that the private
Dataset or Modal volumes were deleted.
