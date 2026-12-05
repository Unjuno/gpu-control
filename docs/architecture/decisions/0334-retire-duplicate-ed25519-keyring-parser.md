# ADR 0334: Retire the duplicate Gateway Ed25519 key-ring parser

- **Status:** accepted and implemented in source.
- **Date:** 2026-12-04
- **Scope:** Gateway trusted public-key configuration.

## Context

`key_config.py` is the runtime owner used by `Settings` for provider-evidence
and candidate-receipt key rings. An older `trusted_ed25519_keyring.py` module
remained after the configuration migrated, but repository-wide reference
search found no caller. Its separate tests exercised `Settings` rather than
that orphaned module, duplicating the current `key_config.py` test suite and
making the old implementation appear active.

The active parser also used `json.loads` directly, despite the Python control
plane already owning duplicate-free, finite JSON decoding in
`gpu_control.json_object`.

## Decision

- Keep `key_config.py` as the sole owner of Gateway key-ring parsing and
  Ed25519 validation.
- Use `gpu_control.json_object.load_json_value` for JSON syntax, UTF-8,
  duplicate-key, and finite-number validation. Keep the key-ring owner
  responsible for its 256 KiB configuration bound, 16-key limit, 8192-byte
  PEM limit, domain key-ID grammar, cryptographic type check, and public error
  mapping.
- Delete the unreferenced `trusted_ed25519_keyring.py` implementation and
  merge its unique `Settings` error-contract cases into `test_key_config.py`.
- Retire ADR 0278 as the historical record of the superseded extraction.

## Consequences

- One Gateway module owns trusted-key parsing, and one shared Python decoder
  owns strict JSON syntax for this boundary.
- Duplicate decoded key names, non-finite numbers, invalid UTF-8, and oversized
  key maps fail closed. Existing accepted key IDs, PEM types, and
  domain-specific error messages remain unchanged.
- There is no public import compatibility contract for the deleted module;
  no production or test caller referenced it.

## Validation

Gateway key configuration and architecture ownership tests, the Gateway API
contract suite, repository architecture/ADR checks, and root Python tests pass.
Independent review found and corrected an unpaired-surrogate error mapping gap;
the key-map owner now preserves its `ValueError` contract for invalid encoding.
No credential, trust setting, provider, admission policy, deployment, or
experiment state changed.
