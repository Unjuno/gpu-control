from __future__ import annotations

import re
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
FULL_SHA_ACTION = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$")


def workflow_files() -> list[Path]:
    return sorted([*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")])


def declared_ci_environment_names() -> set[str]:
    names: set[str] = set()

    def visit(value: object) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "env" and isinstance(child, dict):
                    names.update(str(name) for name in child)
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)
        elif isinstance(value, str):
            names.update(re.findall(r"\$\{\{\s*secrets\.([A-Z][A-Z0-9_]*)\s*\}\}", value))
            if "${{ github.token }}" in value:
                names.add("GITHUB_TOKEN")
            names.update(re.findall(r"(?:^|\s)-e\s+([A-Z][A-Z0-9_]*)=", value))

    for workflow in workflow_files():
        visit(yaml.load(workflow.read_text(encoding="utf-8"), Loader=yaml.BaseLoader))
    return names


def declared_ci_token_permissions() -> set[tuple[str, str, str, str]]:
    permissions: set[tuple[str, str, str, str]] = set()

    def visit(workflow_name: str, value: object, path: tuple[str, ...] = ()) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                key = str(key)
                child_path = (*path, key)
                if key == "permissions":
                    if child_path == ("permissions",):
                        scope = "workflow"
                    elif (len(child_path) == 3 and child_path[0] == "jobs"
                          and child_path[2] == "permissions"):
                        scope = f"job:{child_path[1]}"
                    else:
                        raise AssertionError(
                            f"{workflow_name}: unsupported token permission scope: {child_path}"
                        )
                    assert isinstance(child, dict), (
                        f"{workflow_name}: permissions must be an explicit mapping"
                    )
                    for permission, access in child.items():
                        assert isinstance(access, str), (
                            f"{workflow_name}: permission {permission} must have a literal access level"
                        )
                        permissions.add((workflow_name, scope, str(permission), access))
                visit(workflow_name, child, child_path)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                visit(workflow_name, child, (*path, str(index)))

    for workflow in workflow_files():
        parsed = yaml.load(workflow.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        visit(workflow.name, parsed)
    return permissions


def _env_inventory(workflow: dict) -> dict[tuple[str, str, str], dict[str, str]]:
    inventory: dict[tuple[str, str, str], dict[str, str]] = {}
    for job_name, job in workflow.get("jobs", {}).items():
        if job.get("env"):
            inventory[(job_name, "job", "")] = job["env"]
        for service_name, service in job.get("services", {}).items():
            if service.get("env"):
                inventory[(job_name, "service", service_name)] = service["env"]
        for step in job.get("steps", []):
            if step.get("env"):
                step_name = step.get("name") or step.get("id") or step.get("uses")
                assert step_name, f"environment scope in {job_name} must have a stable step name"
                inventory[(job_name, "step", step_name)] = step["env"]
    return inventory
