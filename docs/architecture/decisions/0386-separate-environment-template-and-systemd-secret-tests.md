# ADR 0386: Separate environment-template and systemd secret tests

## Status

Accepted

## Context

`test_authentication_and_capacity_settings_are_environment_isolated` mixed
environment-template contents and scoped database credentials with systemd
service environment-file attachment and secret isolation. Template ownership
already had a dedicated test module; service access was separately a systemd
unit contract.

## Decision

Keep values, template content, and credential-template ownership assertions in
`test_deployment_environment_ownership.py`, which owns active-template parsing
and the complete runtime-setting inventory. Keep assertions about which systemd
services receive API, provider, evidence, and crypto files in
`test_deploy_units.py`.

## Consequences

- Environment-template edits can be checked independently from systemd unit
  wiring changes.
- Each test module states one configuration boundary and remains in its
  existing Gateway CI suite.
- The refactor changes tests and their organization only, not generated values
  or deployed service behavior.
