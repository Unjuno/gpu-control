# ADR 0138: keep Gateway process-environment reads in explicit owners

## Status

Accepted in PR #72; exact-head CI pending.

## Context

Gateway configuration ownership tests derived the protected environment names
from `Settings.from_env()` and rejected duplicate reads of those names. A new
environment variable read in another module was invisible until somebody
added it to Settings, so route or service code could quietly acquire an
independent configuration path.

## Decision

Guard process-environment access by module as well as by setting name. Gateway
Python modules may access `os.environ` or `os.getenv` only in the existing
owners: `config.py`, `workload_config.py`, `admission.py`, and
`local_backend.py`. The ownership test recognizes direct `os` imports, aliased
module imports, and imported `environ`/`getenv` names. Existing name-level
ownership still requires Settings values to be read only by `Settings.from_env`.

The four owners remain distinct: general Gateway settings, workload registry
input, local CPU admission policy, and the deliberately minimal environment
passed to local subprocesses. This decision does not merge their contracts.

## Consequences

- New process-environment access requires an explicit owner decision and test
  update.
- The current source boundary is static; dynamic imports and reads hidden in
  native extensions are outside its coverage.
- Per-setting inventory, deployment-template coverage, and configuration
  metadata remain open under A11.

## Validation

The Gateway configuration ownership suite passes locally (16 tests), including
a fixture for imported aliases. Full Gateway and package-boundary suites,
compileall, and `git diff --check` pass. Exact-head CI remains pending.
