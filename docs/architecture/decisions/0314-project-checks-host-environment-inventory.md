# ADR 0314: Inventory Project Checks host environment separately

## Status

Accepted

## Context

`configuration-ownership.md` inventories explicit GitHub Actions `env`
declarations and token permissions. The Project Checks runner also reads
GitHub-provided host variables directly: event identity, repository/ref/run
identity, the event-file path, runner temp path, and `PATH`. These values are
provided by the Actions runner rather than declared in the workflow, so the
workflow-declaration comparison could not detect drift in the runner's reads.
The report token is separately declared and scoped to the report job.

## Decision

Inventory the Project Checks host variables in a separate table from YAML
declared settings and token authority. Add an AST contract that compares the
runner's literal environment reads with that table and separately verifies
that `GITHUB_TOKEN` comes from the report step's `github.token` binding.
Document `PATH` as host subprocess lookup state; the workload container keeps
its bounded clean environment.

## Consequences

- The host runtime boundary is explicit without pretending GitHub's injected
  values are repository-owned configuration.
- Adding or removing a direct runner environment read requires updating the
  inventory and owner test.
- The existing explicit-workflow-environment and token-permission inventories
  retain their separate authority.

## Validation

Run `tests/test_workflow_security.py`, Project Checks runner tests, and
`git diff --check`.
