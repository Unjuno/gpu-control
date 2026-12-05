# ADR 0385: Split Hugging Face Space preflight and lifecycle tests

## Status

Accepted

## Context

`test_huggingface_space_backend.py` combined two independently meaningful
boundaries. Preflight tests cover quota, owner allowlisting, private visibility,
completion capability, and the exact remote Gradio endpoint contract before an
evaluation call. Lifecycle tests cover request submission, same-request
reconciliation, result capture, completion receipt publication, and unsupported
cancellation. Both groups also carried the same fake API/client and run
builder.

## Decision

Keep preflight and remote-contract rejection cases in
`test_huggingface_space_preflight.py`. Keep submission and post-submission
lifecycle behavior in `test_huggingface_space_backend.py`. Put their shared
fake API/client, configuration, quota, and run builder in the focused
`huggingface_space_test_support.py` module. Assign both test modules to the
Gateway provider-runtime CI suite.

## Consequences

- A contributor can run the preflight security boundary independently from
  provider request lifecycle behavior.
- Both suites construct the same fixed plan and fake remote surface, avoiding
  drift in fixtures without introducing a general-purpose fixture framework.
- Runtime code, provider behavior, and public contracts do not change.
