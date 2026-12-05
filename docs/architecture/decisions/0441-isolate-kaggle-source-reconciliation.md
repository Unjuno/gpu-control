# ADR 0441: Isolate Kaggle source reconciliation

When a Kaggle push response is ambiguous, recovery must inspect the exact
provider version without submitting again, then prove the provider's source
and execution metadata match the trusted staged plan. This security-sensitive
proof was embedded in `KaggleBackend` alongside lifecycle orchestration.

Move the provider pull, temporary-tree checks, source digest comparison, and
security-sensitive metadata projection into
`kaggle_source_reconciliation.py`. Keep `KaggleBackend.reconcile()` as the
lifecycle entry point and delegate the proof using its already validated
command boundary. Temporary files are scoped and cleaned by the module. The
refactor does not add a retry or permit a replacement Kernel submission.
