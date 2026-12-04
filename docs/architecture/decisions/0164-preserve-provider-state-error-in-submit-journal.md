# ADR 0164: Preserve provider-state errors in the submit journal

Status: accepted

Context: the asynchronous provider submit worker stores a bounded failure code
when dispatch cannot complete. It classified the typed Hugging Face ZeroGPU
missing-receipt error as the generic `provider_operation_failed`, even though
the run remained safely uncertain and was not resubmitted.

Decision: preserve `provider_state_unavailable` in the existing safe error-code
projection for the durable submit record. Keep it nonterminal under the
submission failure policy; status reconciliation continues using the same run
identity and never creates a replacement.

Consequences: immediate and asynchronous status paths identify a missing
ZeroGPU receipt consistently. This changes only bounded error classification,
not dispatch, provider state, account, credential, budget, or cleanup behavior.
