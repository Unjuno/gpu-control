# ADR 0211: Keep backup quiescence aligned with Gateway run states

Status: accepted

## Context

The Gateway backup tool independently embedded the terminal-state list used to
decide whether its run table was quiescent. The PostgreSQL slot-release
function also has a static copy because that function is deployed as SQL.
These decisions concern the same Gateway run rows and must not drift from the
Python Gateway state owner.

## Decision

The backup generator renders its fixed SQL state list from
`gpu_gateway.run_state`. A contract test checks that the static PostgreSQL
function's terminal list is identical to the Gateway owner. The SQL DDL remains
an explicit deployment artifact; this change does not rewrite or apply it.

## Consequences

- Backup quiescence uses the Python Gateway state authority.
- The installed SQL function remains executable without a runtime dependency
  on application code.
- A test catches state-list drift between the SQL function and Python owner.
- No database schema, migration, role, or provider behavior changes.
