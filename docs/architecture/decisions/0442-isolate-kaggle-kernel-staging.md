# ADR 0442: Isolate Kaggle Kernel staging

`KaggleBackend` mixed provider lifecycle orchestration with validation of the
registered Kaggle manifest, safe per-run stage resolution, optional copying
from the trusted source cache, provenance and bundle-digest verification, and
construction of the private, GPU-only, no-internet Kernel metadata.

Move these responsibilities to `KaggleKernelStaging`. Keep
`KaggleBackend.prepare(run)` as the stable lifecycle-facing entry point and
delegate manifest reads for candidate validation to the same staging owner.
This ensures all Kaggle upload plans use one validator and one metadata
builder. The staging module continues to consume only the already materialized
trusted checkout; it does not fetch source or submit a Kernel.
