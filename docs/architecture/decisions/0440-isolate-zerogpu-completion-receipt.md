# ADR 0440: Isolate ZeroGPU completion receipt delivery

The Hugging Face Space lifecycle backend also owned the Sites callback
protocol: fixed endpoint selection, owner/run/capability binding, canonical
request construction, bounded transient retry, and redirect rejection. These
rules form one cohesive security-sensitive boundary and are independently
testable.

Move callback delivery and receipt validation to
`provider_runtime/zero_gpu_completion_receipt.py`. Keep lifecycle ordering and
the existing backend entry points unchanged; the backend delegates at the
same completion points. The receipt module always uses the fixed Sites
endpoint, retries only bounded transient failures, and rejects redirects so a
capability cannot be forwarded to a different origin.
