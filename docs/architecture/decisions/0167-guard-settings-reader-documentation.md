# ADR 0167: guard documented Sites setting readers

**Status:** Accepted for the source candidate

## Context

The Worker architecture check required the configuration inventory to list
every setting name, but it did not ensure that the row cited the module that
actually reads each setting. A stale owner attribution could therefore pass
while the name remained present. Some rows also correctly name readiness or
consumer modules that compose behavior without reading the setting directly.

## Decision

Use the existing static Worker owner map and computed account-evidence
allowlist to derive the direct reader set for each documented settings row.
Require every row to include all its direct readers and every setting to
appear in exactly one row. Permit additional documented composition/consumer
modules; the check verifies required reader citations rather than equating all
row modules with readers.

## Consequences

Changes to direct environment ownership must update the operator-facing
inventory. The guard now checks setting names, single-row placement, and
reader-module coverage, while hosted values and runtime semantics remain
outside this source-level contract.
