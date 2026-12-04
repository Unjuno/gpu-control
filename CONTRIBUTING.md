# Contributing

Contributions are welcome when they preserve the repository's local-first, policy-gated operating model.

## Before changing behavior

Read:

- `AGENTS.md`
- `SECURITY.md`
- `docs/OPERATING_MODEL.md`
- `docs/CONTAINER_VERIFICATION.md` when changing build/runtime behavior
- `policies/agent-policy.yaml`
- `policies/gpu-policy.yaml`
- `policies/container-verification-policy.yaml` when changing container execution

Changes that can execute untrusted workload code or create paid resources require substantially more review than read-only validation changes.

## Development

```bash
uv sync --locked --extra dev
uv run gpu-control self-test
uv run pytest
```

Keep `uv.lock` synchronized with `pyproject.toml`.

The canonical GPU-limit, result, and paid-execution policies live in
`policies/`. After changing one, run `python scripts/sync_policy_resources.py`
to refresh the installable `gpu_control` package copies; CI rejects stale
copies.

## Parallel work

Use current GitHub state and the [architecture backlog](docs/architecture/refactoring-backlog.md)
to assign each change. Before editing, record the intended PR/base (or source
branch), owning branch/worktree, exact base SHA, owned paths or domain,
dependencies, and acceptance checks in the issue/PR description or agent task
handoff. Check for an existing worktree or PR that already owns the same
slice.

Give each worktree one writer. Prefer independent domain slices; serialize
changes to shared contracts, registries, D1 migrations, policy/agent
instructions, generated outputs, and build/deployment files. Assign one
integration owner for changes that cross those boundaries. Do not reset,
clean, switch, or remove another worktree, or overwrite uncommitted changes.

Integrate dependent slices in order by commit. After integration, rerun the
affected checks against the combined source; individual branch results do not
prove the combination. Record evidence against the exact source SHA, and keep
source, CI/review, merge, deployment, and live acceptance as separate states
in the [architecture progress log](docs/architecture/refactoring-progress.md).

## Design expectations

Prefer changes that are:

- reproducible;
- small and testable;
- provider-agnostic at the public interface;
- explicit about cost and runtime;
- fail-closed around paid compute;
- explicit about trust boundaries;
- safe to publish and safe to run from a public repository.

Do not add arbitrary shell execution as a workflow input or provider API escape hatch.

Provider adapters must consume an `ApprovedExecutionPlan`; they must not allocate resources directly from a raw workload request.

## Workload assumptions

The initial workload contract is a finite container job identified by repository plus immutable commit SHA. Interactive remote sessions and long-lived services are outside the default MVP contract.

A public workload repository is still untrusted code. Source verification is read-only; Docker build/run requires the separate isolation rules in `docs/CONTAINER_VERIFICATION.md`.

## Container execution changes

Generic container execution is currently denied by `policies/container-verification-policy.yaml`.

A pull request that enables or broadens container execution must demonstrate, with automated tests where practical:

- disposable isolated workers;
- no provider credentials or repository write credentials in the workload environment;
- no privileged mode, host mounts, host networking, Docker socket, or SSH forwarding;
- bounded wall-clock time, CPU, memory, process count, logs, and artifacts;
- offline restricted runtime defaults;
- explicit authenticated authorization for workload code execution;
- hostile Dockerfile/runtime cases;
- separation from later provider-credential jobs.

Do not enable generic execution first and promise isolation later.

## Pull requests

A pull request should explain:

- what layer is changing: validation, policy, source verification, container execution, execution-plan gating, or provider integration;
- whether the change executes untrusted workload code;
- whether the change can create or prolong billable resources;
- what credentials are present in each execution stage;
- what tests cover the new behavior;
- how failure and cleanup behave.

For provider integrations, include tests for allocation failure, execution failure, timeout, cancellation, and cleanup. Unknown price, missing approved execution plan, or unknown policy state must fail closed.
