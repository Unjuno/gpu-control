# Connect another MCP client

GPU Control has one owner-scoped experiment control plane with exactly one
configured human owner. ChatGPT and any compatible remote MCP client can
connect to the same MCP URL as that owner using their supported authentication
flow. They share the same plans, provider policies, run history, results,
artifacts, and cleanup records. No client receives provider credentials.

“Use it from another chat, agent, or compatible automation client” means
connecting that client to this remote MCP endpoint and authenticating as the
already linked owner. It does not mean an anonymous public API or a separate
provider-specific integration. Each OAuth client has its own revocable grant,
while owner identity, authorization, budget checks, and the run ledger remain
shared. The MCP contract is the product interface; ChatGPT-specific Sites
identity is one transport adapter to that same owner-scoped contract.
The client and its account/workspace policy must also allow the relevant MCP
tools. A server-side OAuth grant cannot override a client-side restriction or
the native confirmation policy for write-capable tools.

## Release status

Client support requires migration `0036_mcp_oauth_clients.sql`, the deployed
OAuth routes and a successful owner handshake. See [release checks](../../docs/STATUS.md)
for dated evidence. A successful ChatGPT Sites session alone cannot establish
that a third-party client completed this handshake.

## Requirements

The client must support remote MCP over Streamable HTTP, OAuth authorization
code with PKCE S256, protected-resource and authorization-server metadata, and
Dynamic Client Registration (public clients without a client secret). A client
that cannot complete this flow is not compatible; do not work around that by
copying a bearer token into a prompt or using a provider key as a substitute.

New public-client registrations must complete owner authorization within
24 hours. An in-progress consent can finish within its original deadline.
If an unused registration expires, repeat dynamic registration from the
client. No provider credential needs to change. The service retains existing
registrations and clients that completed consent. It allows up to 256 unused
registrations and 1,024 clients overall, in addition to rate controls.

## Connect and verify

1. Add the remote MCP endpoint shown below to the client's MCP settings. Choose
   OAuth or "sign in" when prompted; do not configure a provider API key.
2. Complete the GPU Control authorization page. Sign in with the GitHub account
   already linked to the GPU Control owner and grant the scopes the client
   needs. Use `experiments:read` for tool discovery and `account:private_read`
   to inspect providers and existing runs. Add `experiments:execute` and
   `experiments:delegated_execute` only when the client is meant to prepare
   and submit experiments.
3. In a new client conversation, ask it to list current provider capabilities
   and existing runs without starting an experiment. The agent should call
   `experiment_capabilities` and `experiment_list`; this confirms OAuth, tool
   discovery, and owner scoping without allocating compute.
4. For an execution request, tell the agent the repository or workload and the
   intended provider/cost constraint in ordinary language. The agent resolves
   current capabilities, prepares the exact plan, and uses the shared ledger;
   provider IDs and retry keys are server-managed. Client-side write
   confirmations and exact-plan authorization still apply.

## Use it from a conversation

After the client is connected and the current release exposes the requested
route, use ordinary language. Do not look up registration IDs, run IDs, commit
SHAs, or retry keys yourself. For example:

> https://github.com/owner/repository の実験をGPU Controlで実行してください。まず現在の
> capabilitiesを読み、このリポジトリを実行できるproviderと必要条件を
> 確認してください。無料経路を優先し、有料providerへは切り替えないで
> ください。実行できるなら、最新の正確なplanを作ってから実行し、同じrunの
> 結果、artifactのchecksum、cleanupまで確認してください。必要な内部IDは
> 自分で取得して保持してください。実行に必要なアカウント接続や、私が
> まだ示していない費用・quotaの判断があれば、そこで止めて具体的に教えて
> ください。

For a portable, standalone matrix evaluation, select a repository file ending
in `_tensor.py` such as [this two-layer model](../../examples/owner_mlp_tensor.py).
The pinned RunPod worker uses a separate GPU process for this file type.
ZeroGPU accepts the same Python client. Use `from tensor_client import matrix`
and at least one matrix multiplication with `@`. Supply little-endian float32
values. Save flat metrics in `GPU_CONTROL_CHECKPOINT_DIR/metrics.json` (8 KiB
maximum). Keep stdout and stdin free for the tensor protocol. The child has
no device, network, packages or arbitrary file writes. Verify the synchronized
matrix count, metric values and resource release separately. Native CUDA
scripts on RunPod still require namespace support, which remains unverified.
Never switch files or providers after a failure or retry an uncertain send.

The agent should use the currently advertised tools and route capabilities. A
repository connection or registration is not itself proof that the source can
run. If no admitted provider supports that repository, the agent must report
the blocker rather than substitute a fixed demo or a paid provider. A current
request to run an eligible free workload covers one exact prepared plan.
For RunPod, obtain approval for the exact paid plan and submit only once.
A client may still show its native write-action confirmation.

For a read-only check, say: “GPU Controlで現在使えるprovider、workload、費用・
quota上の制約を確認してください。実験は開始しないでください。”

These prompts describe the intended client-neutral workflow, not proof that
every route is deployed. The release status above and live capability response
take precedence. Do not select Google Colab for a new GPU Control experiment.

ChatGPT's existing GPU Control Sites connection uses ChatGPT's authenticated
Sites identity. It does not need the separate OAuth registration described
here. Codex or another compatible MCP client uses the external OAuth flow and
the same owner-scoped tools and records. Whether an agent can invoke a write
tool also depends on that client's account, workspace, and tool-permission
settings; connecting successfully does not guarantee write access. OpenAI's
[current custom-MCP guidance](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
limits personal Pro connections to read/fetch, while full MCP write support is
available on Business, Enterprise, and Edu. Verify the permissions offered by
the actual ChatGPT connection rather than assuming an external-client grant
changes them. [Codex's MCP setup guide](https://developers.openai.com/learn/docs-mcp)
documents adding a remote HTTP MCP endpoint and reuses the same MCP config
between Codex CLI and the IDE extension; authentication is completed by the
selected MCP server/client flow.

The endpoint is:

`https://gpu-control-sites.unjuno.chatgpt.site/mcp`

On first connection the client registers itself and opens the GPU Control
authorization page. Sign in to GitHub with the same account already linked to
your GPU Control owner, review the requested scopes, and authorize the client.
If the GitHub account has not been linked, first complete the existing
`github_connection_start` flow in ChatGPT, then restart the external client's
connection.

Start with a read-only `training_list` call. Check that the returned history
belongs to the expected owner. Never use a training submission to test login.

## Scopes

An external client can discover the tools with `experiments:read` alone.
Read-only tool calls require `account:private_read`, which includes discovery.
This covers private lists, source previews, artifact reads and
`experiment_capabilities`, which can include budget details and pending runs.
If a previously connected client receives HTTP 403 with
`scope="account:private_read"`, reconnect it with that scope to inspect
the account. Refreshing the existing token preserves its original scopes.
Write-capable tools, including `training_status`, require
`experiments:execute` and explicit `experiments:delegated_execute` consent.
ChatGPT Sites uses its existing owner identity. All clients retain the
same provider admission, budget, exact approval and cleanup checks.

To continue one active unsent plan from another conversation, select the
unique match in `training_list.prepared_plans`. If the original response
is missing, call `training_status` with its `run_id` and only
`resume_prepared=true`. This mode requires both private account access
and live status permission for OAuth clients. It can check RunPod capacity.
It never creates a plan, changes a deadline, authorizes spending or advances
a submitted run. Use the returned `approved_plan` only under the original
execution rules, including individual paid approval for RunPod. On a
conflict, check the owner list before doing anything else.

Do not paste access or refresh tokens into a chat, shell history, source file,
or provider configuration. Let the MCP client store and refresh them in its
credential store. Disconnect/revoke the client from its MCP account settings;
the OAuth revocation endpoint revokes that token family, and refresh-token
reuse also revokes the family. Revoking a client registration blocks its
existing access and refresh tokens across all its grants. Other clients
retain their own grants.

## Retired Colab route

Do not prepare or start new Colab experiments. Historical run records should
remain available through the owner-scoped list. Stale writes are rejected with
`PROVIDER_RETIRED`. On earlier deployments the status/reconcile implementation
can advance an unfinished run. Use list only when old tools are still advertised.
The current reader checks saved state, owner, cleanup and object integrity.
Retirement does not revoke any Google connection or delete existing data.

Likewise, this OAuth flow authenticates an MCP client but does not enable a
provider, create an experiment, or deploy the Site.

### When a RunPod GPU is busy

`RUNPOD_WAITING_FOR_GPU` means the dedicated endpoint has no capacity for
the chosen device. No GPU job was submitted. Keep the selection, wait, and
use `training_preview` again. Never resubmit an uncertain job. A deployment
operator may alternatively pin **one** catalog device to that endpoint and
review a new price and funding record. Supported RunPod profiles are T4,
L4, RTX 3090, RTX A4000, RTX A5000, A40, RTX A6000, and RTX 4090. Existing
T4/L4 manifests still select only T4/L4. All other manifests bind the single
device. Any change of device requires a new plan and exact paid approval.
The worker checks the single assigned GPU name before running user code.
Device identity by itself does not prove GPU utilization or resource release.

A preview may report both `capacity_wait_reason` and
`operator_review_required`. Wait for capacity and have the operator review
the current funding terms. Neither condition calls for payment approval.
A saved RunPod proposal includes `expires_at_jst`. When the current prepaid
review covers the full preparation window, the unsent proposal can remain
valid for up to 30 minutes. Repeating prepare with the same idempotency key
cannot extend it. Approval remains specific to one paid plan, lasts at most
10 minutes, and is consumed on dispatch. Submission still checks the
current owner, source, funding record, worker, queue and budget.

For unresolved Kaggle sends, use only `training_list`. Match by run ID
in `machine_state.kaggle_recoveries` for multiple holds. The singular
`kaggle_recovery` describes the first hold. A missing or unreadable
record leaves receipt and release unknown. Do not poll or resubmit.

For an owner Kaggle success, use `training_status(saved_only=true)` for
history. If the owner requests release verification and coverage for a
metered control read is current, pass `reconcile_kaggle_cleanup=true`
with that run ID alone. Never use it to resolve an uncertain send.
A receipt confirms the private version ended, the authenticated account
had zero GPU time reserved at the check, and the bound control sandboxes
stopped. No further polling is required. Stored inputs, final charges
and whole-program GPU use are outside this scope.

For history, `result_available` includes failure records. Check `state` and
the optional `failure_code` before describing an outcome. RunPod may finish
transport while its worker fails. The cleanup state tracks compute and
temporary inputs separately from the outcome and the eventual bill.
