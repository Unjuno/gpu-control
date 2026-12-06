from __future__ import annotations

import ast
import re

import yaml

from _architecture_support import REPOSITORY_ROOT, _environment_reads
from _workflow_security_support import (
    ROOT,
    WORKFLOWS,
    _env_inventory,
    declared_ci_environment_names,
    declared_ci_token_permissions,
    workflow_files,
)


def test_ci_environment_inventory_matches_workflow_declarations() -> None:
    inventory = (ROOT / "docs" / "architecture" / "configuration-ownership.md").read_text(
        encoding="utf-8"
    )
    section = inventory.split("## CI-only environment and token scope", 1)[1].split(
        "## Project Checks runner environment", 1
    )[0]
    documented: set[str] = set()
    for line in section.splitlines():
        if not line.startswith("|") or line.lstrip().startswith("| ---"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not cells or cells[0] == "Runtime owner":
            continue
        documented.update(re.findall(r"`([A-Z][A-Z0-9_]*)`", cells[1]))

    assert documented == declared_ci_environment_names()

def test_project_checks_runtime_environment_inventory_matches_runner_reads() -> None:
    inventory = (ROOT / "docs" / "architecture" / "configuration-ownership.md").read_text(
        encoding="utf-8"
    )
    section = inventory.split("## Project Checks runner environment", 1)[1].split(
        "## CI token permission scopes", 1
    )[0]
    documented: set[str] = set()
    for line in section.splitlines():
        if not line.startswith("|") or line.lstrip().startswith("| ---"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not cells or cells[0] == "Runtime owner":
            continue
        documented.update(re.findall(r"`([A-Z][A-Z0-9_]*)`", cells[1]))
    command_path = REPOSITORY_ROOT / "project_control" / "command.py"
    execution_path = REPOSITORY_ROOT / "project_control" / "execution.py"
    runner_path = REPOSITORY_ROOT / "project_control" / "runner.py"
    command_tree = ast.parse(command_path.read_text(encoding="utf-8"), filename=str(command_path))
    execution_tree = ast.parse(
        execution_path.read_text(encoding="utf-8"), filename=str(execution_path)
    )
    runner_tree = ast.parse(runner_path.read_text(encoding="utf-8"), filename=str(runner_path))
    actual = _environment_reads(
        ast.Module(body=command_tree.body + execution_tree.body + runner_tree.body, type_ignores=[]),
        mapping_function="validate_event",
    )
    workflow = yaml.load((WORKFLOWS / "project-checks.yml").read_text(encoding="utf-8"),
                         Loader=yaml.BaseLoader)
    token_bindings = []
    assert "GITHUB_TOKEN" not in workflow.get("env", {})
    for job_name, job in workflow["jobs"].items():
        assert "GITHUB_TOKEN" not in job.get("env", {})
        for step in job.get("steps", []):
            if "GITHUB_TOKEN" in step.get("env", {}):
                token_bindings.append((job_name, step.get("name"), step["env"]["GITHUB_TOKEN"]))

    assert actual == documented
    assert token_bindings == [(
        "report", "Publish sanitized result from a separate runner", "${{ github.token }}"
    )]

def test_ci_token_permission_inventory_matches_workflow_scopes() -> None:
    inventory = (ROOT / "docs" / "architecture" / "configuration-ownership.md").read_text(
        encoding="utf-8"
    )
    section = inventory.split("## CI token permission scopes", 1)[1].split(
        "## Sites Worker settings", 1
    )[0]
    documented: set[tuple[str, str, str, str]] = set()
    for line in section.splitlines():
        if not line.startswith("|") or line.lstrip().startswith("| ---"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells[0] == "Workflow":
            continue
        assert len(cells) == 5, f"Expected five CI permission inventory cells: {line}"
        values = [re.fullmatch(r"`([^`]+)`", cell) for cell in cells[:4]]
        assert all(values), f"CI permission inventory values must be code-formatted: {line}"
        documented.add(tuple(match.group(1) for match in values if match))

    assert documented == declared_ci_token_permissions()

def test_workflow_environment_names_and_scopes_match_the_inventory() -> None:
    expected = {
        "ci.yml": {
            ("sites-worker", "job", ""): {"MIGRATION_BASE_SHA": "${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha || github.event.before }}"},
            ("reference-workload", "step", "Run with bounded container privileges"): {
                "GPU_CONTROL_SECRET_SENTINEL": "host-only-sentinel",
            },
        },
        "dry-run.yml": {
            ("validate", "job", ""): {
                "TARGET_REPO": "${{ inputs.target_repo }}",
                "TARGET_SHA": "${{ inputs.target_sha }}",
                "DOCKERFILE_PATH": "${{ inputs.dockerfile_path }}",
                "GPU_PROFILE": "${{ inputs.gpu_profile }}",
                "MAX_RUNTIME_MINUTES": "${{ inputs.max_runtime_minutes }}",
                "MAX_COST_USD": "${{ inputs.max_cost_usd }}",
            },
            ("validate", "step", "Validate request and verify source (no GPU resources are created)"): {
                "GITHUB_TOKEN": "${{ github.token }}",
            },
        },
        "gateway-ci.yml": {
            ("gateway", "step", "Sites-owned provider runtime and compatibility contracts"): {
                "PYTHONPATH": "${{ github.workspace }}/gateway:${{ github.workspace }}/sites/gpu-control-sites/modal:${{ github.workspace }}/src",
            },
            ("gateway-api-contracts", "step", "Run in-process Gateway experiment API contracts"): {
                "PYTHONPATH": "${{ github.workspace }}/gateway:${{ github.workspace }}/sites/gpu-control-sites/modal:${{ github.workspace }}/src",
            },
            ("gateway-postgres-contracts", "service", "postgres"): {
                "POSTGRES_USER": "gateway",
                "POSTGRES_PASSWORD": "gateway-test",
                "POSTGRES_DB": "gpu_control_test",
            },
            ("gateway-postgres-contracts", "job", ""): {
                "GATEWAY_TEST_DATABASE_URL": "postgresql+psycopg://gateway:gateway-test@127.0.0.1:5432/gpu_control_test",
            },
            ("gateway-postgres-contracts", "step", "Run PostgreSQL-backed concurrency, migration, and OAuth contracts"): {
                "PYTHONPATH": "${{ github.workspace }}/gateway:${{ github.workspace }}/sites/gpu-control-sites/modal:${{ github.workspace }}/src",
            },
        },
        "project-checks.yml": {
            ("execute", "step", "Remove workload container after timeout or cancellation"): {
                "RUN_ID": "${{ github.run_id }}",
            },
            ("report", "step", "Publish sanitized result from a separate runner"): {
                "GITHUB_TOKEN": "${{ github.token }}",
            },
        },
        "publish-map-training.yml": {
            ("publish", "job", ""): {
                "MAP_SOURCE_REVISION": "d32ae5ba1df27f2c93915b68e78ce67a60254c64",
                "MAP_PYTHON_BASE": "python@sha256:807598ca5fc229ee3c3df79960185d05138befcd43ebc337d0a0ac3d19612285",
            },
        },
        "publish-runpod-canary.yml": {
            ("publish", "job", ""): {"SOURCE_REVISION": "${{ github.event.pull_request.head.sha }}"},
            ("publish-image", "job", ""): {"SOURCE_REVISION": "${{ github.sha }}"},
        },
    }
    expected["project-checks-ci.yml"] = {}

    actual_names = {path.name for path in workflow_files()}
    assert actual_names == set(expected)
    for name, expected_inventory in expected.items():
        workflow = yaml.load((WORKFLOWS / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        assert _env_inventory(workflow) == expected_inventory, name
