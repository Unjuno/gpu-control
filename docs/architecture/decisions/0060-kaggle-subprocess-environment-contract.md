# ADR 0060: Make the Kaggle subprocess environment explicit

**Status:** Accepted  
**Date:** 2026-11-30

## Context

The Kaggle CLI runs in a worker process that may have credentials and runtime
settings for other providers. `_default_runner()` filtered the parent
environment through an explicit allowlist, but the test only asserted that
several known secrets were absent. It did not fix the full child environment
contract, and the Modal owner scanner did not inventory static names copied
through `os.environ.items()`.

## Decision

Keep the process-variable allowlist in
`KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS` in the Kaggle backend. Copy only present
values from that set, then add the distinct `KAGGLE_API_TOKEN` and a fresh
temporary `HOME`. The Gateway test isolates allowlisted parent values and
asserts exact child key equality. The Modal ownership scanner resolves literal
sets used to filter `os.environ.items()` and requires those keys to have
declared readers.

## Consequences

- Adding or removing an inherited Kaggle process variable requires an explicit
  source change and updates both ownership and runtime boundary evidence.
- Provider credentials remain excluded unless separately and explicitly
  projected; the Kaggle token remains the only provider credential in the
  child environment.
- This contract covers the key set and filtering source; it does not prove
  external proxy or certificate behavior.
