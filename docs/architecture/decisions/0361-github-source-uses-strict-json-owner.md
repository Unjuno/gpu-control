# ADR 0361: Use the strict JSON owner for GitHub source responses

## Status

Accepted

## Context

`gpu_control.source` bounded GitHub API response bytes but decoded them with
native `json.loads`. Unlike the shared `gpu_control.json_object` contract, that
accepted duplicate object keys and non-finite numeric values. The response
shape remains owned by source verification, while JSON syntax, UTF-8, duplicate
keys, finite numbers, and the byte ceiling belong to the common decoder.

## Decision

Decode GitHub API response bytes with `load_json_value`, passing the existing
2 MiB bound. Translate `JsonObjectError` into the existing
`SourceVerificationError` message. Keep response shape, repository visibility,
commit identity, and Dockerfile checks in `source.py`.

The architecture contract includes `source.py` among the consumers required to
use the strict JSON owner.

## Consequences

- Duplicate keys and non-finite numbers in GitHub API JSON fail closed.
- The bounded-read behavior and public source-verification error remain stable.
- Domain-specific response validation remains local to source verification.
