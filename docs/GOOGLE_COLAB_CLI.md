# Google Colab is retired from GPU Control

Google Colab is not one of GPU Control's execution providers. The product
supports Modal, Kaggle, Hugging Face Hub/ZeroGPU, and RunPod. Do not register,
prepare, submit, reconcile, or suggest a new Colab job through GPU Control.

The Sites Worker keeps a narrow compatibility surface for old MCP clients and
historical records. Stale Colab operation calls return `PROVIDER_RETIRED`;
owner-scoped reads of already-recorded runs and artifacts remain available.
The existing Colab D1 migrations and records are retained. This retirement
does not revoke Google OAuth credentials, delete Google sessions, or stop
external runtimes. If a historical runtime needs cleanup, first establish its
owner and exact resource identity, then handle it as a separately authorized
recovery task.

Google's standalone Colab CLI or Colab MCP can still be used independently by
their own clients, but such work is outside GPU Control's owner-bound run
ledger, budget enforcement, artifact verification, and cleanup evidence. It
must not be presented as a GPU Control route or used as an implicit fallback.

See [current release status](STATUS.md), the
[four-provider control plane](architecture/sites-four-provider-control-plane.md),
and the historical [Colab architecture record](architecture/google-colab-provider.md).
