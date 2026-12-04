# ADR 0054: Partition PostgreSQL runtime-role tests by contract

**Status:** Accepted
**Date:** 2026-11-30

## Context

`test_database_runtime_roles.py` combined database ACL declarations, normal
Gateway Store operations under effective API/worker roles, schema inspection,
and post-restore function ownership. Its four tests occupied more than 650
lines and were not invoked by the PostgreSQL CI job.

## Decision

Keep ACL and ownership assertions in the existing module. Move effective Store
path coverage and read-only schema inspection to separate modules. Keep the
role-scoped transaction helper, deploy path and role names in one support
module. Add all three modules to the disposable PostgreSQL CI job.

## Consequences

- Reviewers can locate each database permission contract directly.
- The original four test functions and their control flow remain unchanged.
- PostgreSQL CI now executes the ACL, Store path and read-only checks against
  its isolated test database.
