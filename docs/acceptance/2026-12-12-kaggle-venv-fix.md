# Kaggle owner-source environment setup — 2026-12-12

This is a CPU-only provider diagnosis and fix verification. It is not a GPU
execution, a live Sites release, or evidence that the older ambiguous kernel
was absent or cleaned up.

- The already failed private GPU fixture `736cfe800ca5292a30d2f9a749a557cd`
  returned `TRAINING_SETUP_FAILED`. Its exact private kernel version was read
  without creating a new GPU job. Its original report did not preserve the
  underlying exception, so its failure cause is not independently proven.
- A separate private CPU preflight used the failed fixture's verified Dataset,
  exact worker modules and a stub in place of repository execution. Source
  mount and SHA-256 validation succeeded. Dependency setup raised
  `CalledProcessError` on Kaggle Python 3.13; the CPU image reported
  `torch==2.11.0+cpu`.
- A second private CPU diagnostic checked the Python environment directly.
  `python -m venv --system-site-packages` returned 1 with an ensurepip failure.
  `python -m venv --system-site-packages --without-pip` returned 0, the created
  interpreter could see provider Torch, and the host pip supported an explicit
  `--python` target. Provider state for that diagnostic was `complete`.
- The candidate now uses `--without-pip` for an explicitly declared Kaggle
  provider runtime that does not itself declare pip, and targets that venv with
  the host pip for hash-locked, offline wheels. The legacy pip-as-runtime and
  other dependency installation paths remain unchanged.
- A third private CPU preflight used the patched worker bundle and the same
  verified source. It substituted the actual CPU image's installed Torch
  version for the GPU image's declared version and stubbed repository execution.
  Setup completed on Python 3.13. This verifies the CPU setup path only; it does
  not establish the GPU image's Torch version or execute model code.

All three preflight notebooks were private, had GPU disabled, and reached
provider state `complete`. Their saved notebook records remain in the account;
provider-side worker cleanup was not independently observed. The separate
kernel `0acf6fb70f4d806dad67345e56adcdbf` remains submission-uncertain and was
not resubmitted. A new exact owner-bound GPU run still needs its normal
authorization, quota checks, release gates, GPU evidence and cleanup check.
