# ADR 0038: Guard Modal provider credential reader locations

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-30
- **Scope:** selected credential environment reads in the Modal provider
  adapter and Kaggle submission runtime.

## Context

The architecture inventory described separate adapter-signing, Kaggle, Hugging
Face, and RunPod credential consumers. The AST ownership contract protected
MAP and owner-selected training configuration, but did not require these
provider credential reads to remain at the documented locations. A credential
read could be copied to another runtime module without failing the guard.

## Decision

- Extend `SETTING_OWNERS` in `test_configuration_ownership.py` to cover
  `PROVIDER_ADAPTER_KEY_ID`, `PROVIDER_ADAPTER_HMAC_KEY_B64`,
  `KAGGLE_API_TOKEN`, `HF_ARTIFACT_WRITE_TOKEN`, `HF_SPACE_READ_TOKEN`, and
  `RUNPOD_API_KEY`.
- Compare exact paths relative to the Modal package root, not just basenames.
- Represent one-reader settings as a string to preserve existing guard
  consumers; represent only intentional multiple-reader settings as a tuple.
- Keep the two `KAGGLE_API_TOKEN` readers explicit: adapter readiness/provider
  construction and Kaggle subprocess credential projection. They serve
  different execution stages and must not be consolidated into a value that is
  projected beyond the subprocess allowlist.
- Require a new explicit owner-map entry before a declared credential reader
  can be moved or duplicated.

## Consequences

- Credential access boundaries have executable regression coverage in the
  same test contract as MAP and owner-selected configuration ownership.
- The test records source ownership only. It does not inspect or reveal Modal
  Secret values, nor establish which secrets exist in the hosted account.
- The guard remains limited to its declared settings and the AST access forms
  it recognizes; this is not a complete proof over arbitrary dynamic Python.

## Validation

The existing Python 3.12 Modal configuration ownership suite compares all
declared readers to their exact expected module paths. No provider API or
credential store is accessed by the test.
