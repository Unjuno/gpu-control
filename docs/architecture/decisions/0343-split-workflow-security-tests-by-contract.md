# ADR 0343: Split workflow security tests by contract

## Status

Accepted for the isolated A549 refactoring batch.

## Context

`test_workflow_security.py` combined environment and token-scope inventory
consistency with action pinning, credential boundaries, publication rules, and
CI trigger policy. These contracts change for different reasons. Inventory
parsing helpers also belonged beside neither narrower test concern.

## Decision

- Keep environment and token-scope inventory checks in
  `test_workflow_environment_inventory.py`.
- Keep action immutability, credential scoping, publishing restrictions, and
  required-check trigger behavior in `test_workflow_security.py`.
- Put shared workflow discovery and inventory parsing in the focused
  `_workflow_security_support.py` module.
- Preserve all 14 existing test functions and assertions without behavior
  changes. The repository's full pytest CI collects both suites automatically.

## Consequences

Contributors can run configuration inventory contracts independently from
release and permission-policy checks. Both suites read the same parsed
workflow inventory helpers, avoiding duplicated interpretation of YAML.
