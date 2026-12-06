# ADR 0492: Isolate Project Checks execution workflow

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** validated Project Checks execution and result persistence.

## Context

After command admission, source staging, trusted-container execution, and
publication had clear owners, `runner.py` still implemented the complete
execute-mode lifecycle inline. It combined live-comment revalidation, source
directory creation, source staging, workload execution, failure sanitization,
and report persistence. That left the CLI entrypoint coupled to every use-case
step and made lifecycle behavior harder to test independently.

## Decision

Make `project_control.workflow.execute_check` the single owner of that
use-case. The runner supplies validated inputs and the runner temporary
directory, then returns control to the CLI after the workflow writes its
bounded report. Keep validation and publication mode dispatch in the runner.
Inject verification, staging, and execution collaborators for deterministic
offline tests. Preserve the report schema and stable failure codes; never put
exception text or workload output into a failed public report.

## Consequences

- The CLI remains a small composition root.
- The lifecycle and its report outcomes can be tested without GitHub or Docker.
- Existing subprocess/container and public-report boundaries remain in their
  established modules.
- A test guards unique workflow ownership and the runner's delegation.
- Existing Project Checks behavior and provider admission remain unchanged.
