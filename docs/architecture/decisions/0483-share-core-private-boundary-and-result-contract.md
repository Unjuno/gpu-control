# ADR 0483: Share the core private boundary and RunPod result contract

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** Python core module boundaries and authenticated RunPod results.

## Context

Gateway had a static rule against calling another module's private APIs, but
reusable Python core had no equivalent. RunPod's log and Network Volume result
collectors also depended on private helpers owned by the log collector for
bounded JSON decoding, completion identity/schema validation, and immutable
payload projection. Separately, workloads owned domain-to-JSON conversion while
capabilities imported that private helper.

## Decision

Use one test-only AST scanner for core and Gateway private imports and
cross-object private attribute reads/calls. Keep its narrow allowances for
same-object `self`/`cls`/`super()` helpers and the documented Gateway copied
runtime loader.

Give `providers/runpod_result_contract.py` the public shared operations for
bounded RunPod result object parsing, trusted result identity, supported result
schema validation, and immutable payload projection. Both result transports
call this contract; each retains its own transport and completion-evidence
handling.

Make `canonical_json.json_compatible_value` the owner of Enum, Decimal, tuple,
list, and dict conversion to the domain JSON shape. Workloads and capabilities
depend on that public helper. Use `dataclasses.fields()` for dataclass field
reflection rather than `__dataclass_fields__`.

## Consequences

- Both Python packages enforce the same module-local private API rule.
- RunPod validation rules no longer have a transport-specific implementation
  owner; transport-specific errors and authentication remain in their callers.
- Domain JSON conversion has one public owner.
- Source module graph grows from 59 / 242 to 60 / 245; Gateway remains 90 / 290.
- No persisted or provider-facing schema is changed.
- Static checks do not detect arbitrary dynamic attribute access.
