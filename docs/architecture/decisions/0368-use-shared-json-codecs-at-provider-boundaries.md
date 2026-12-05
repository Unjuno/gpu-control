# ADR 0368: Use shared JSON codecs at provider boundaries

## Status

Accepted

## Context

Modal Sandbox metrics were decoded with native `json.loads` and then encoded a
second time solely to reject non-finite numbers. Provider challenge binding
also duplicated canonical serialization and parsed its own serialized object
with native `json.loads`. Both paths are bounded internal/provider boundaries
and should use the existing shared codec owners.

## Decision

Decode optional Modal metrics with `gpu_control.json_object.load_json_object`.
Malformed, duplicate-key, or non-finite metrics remain omitted as best-effort
metadata; process success continues to depend only on the provider exit code.
Use `gpu_control.canonical_json.canonical_json` for provider challenge identity
bytes and the shared object decoder to normalize tuple values back to JSON
arrays. Enforce both modules in the JSON consumer architecture contract.

## Consequences

- Ambiguous or non-finite provider output cannot enter metrics as parsed data.
- Provider challenge digest bytes continue to use the shared canonical JSON
  contract; lease persistence and recovery schemas do not change.
- Workload stdout remains untrusted evidence and does not establish scientific
  correctness or GPU usage.
