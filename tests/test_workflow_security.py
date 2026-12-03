import ast
from pathlib import Path
import re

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


def _project_runner_environment_reads() -> set[str]:
    runner = ROOT / "project_control" / "runner.py"
    tree = ast.parse(runner.read_text(encoding="utf-8"), filename=str(runner))
    reads: set[str] = set()
    os_names = {"os"}
    environ_names = {"environ"}
    getenv_names = {"getenv"}
    mapping_names = {"env"}  # validate_event(event, env, policy)

    def name(node: ast.AST) -> str | None:
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None

    def targets(node: ast.AST) -> set[str]:
        if isinstance(node, ast.Name):
            return {node.id}
        if isinstance(node, (ast.Tuple, ast.List)):
            return set().union(*(targets(item) for item in node.elts))
        return set()

    def os_attr(node: ast.AST, attr: str) -> bool:
        return (isinstance(node, ast.Attribute) and node.attr == attr
                and isinstance(node.value, ast.Name) and node.value.id in os_names)

    # Resolve import and simple assignment aliases used to access os.environ.
    for _ in range(len(tree.body) + 1):
        changed = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for item in node.names:
                    if item.name == "os":
                        alias = item.asname or item.name
                        if alias not in os_names:
                            os_names.add(alias)
                            changed = True
            elif isinstance(node, ast.ImportFrom) and node.module == "os":
                for item in node.names:
                    aliases = environ_names if item.name == "environ" else (
                        getenv_names if item.name == "getenv" else set()
                    )
                    alias = item.asname or item.name
                    if alias not in aliases:
                        aliases.add(alias)
                        changed = True
            elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                value = node.value
                targets_ = node.targets if isinstance(node, ast.Assign) else [node.target]
                if os_attr(value, "environ") or (isinstance(value, ast.Name) and value.id in environ_names):
                    aliases = environ_names
                elif os_attr(value, "getenv") or (isinstance(value, ast.Name) and value.id in getenv_names):
                    aliases = getenv_names
                else:
                    continue
                new_aliases = set().union(*(targets(target) for target in targets_)) - aliases
                if new_aliases:
                    aliases.update(new_aliases)
                    changed = True
        if not changed:
            break

    def add_key(node: ast.AST) -> None:
        reads.add(name(node) or f"<dynamic-env-key:{node.lineno}>")

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "validate_event":
            mapping_names.update(arg.arg for arg in node.args.args[1:2])
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name):
            if node.value.id in mapping_names:
                mapping_names.update(set().union(*(targets(target) for target in node.targets)))
        if isinstance(node, ast.Subscript):
            if os_attr(node.value, "environ") or (
                isinstance(node.value, ast.Name) and node.value.id in environ_names
            ):
                add_key(node.slice)
            elif isinstance(node.value, ast.Name) and node.value.id in mapping_names:
                add_key(node.slice)
        if isinstance(node, ast.Call) and node.args:
            is_get = (isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                      and ((os_attr(node.func.value, "environ")) or
                           (isinstance(node.func.value, ast.Name) and
                            node.func.value.id in environ_names | mapping_names)))
            is_getenv = os_attr(node.func, "getenv") or (
                isinstance(node.func, ast.Name) and node.func.id in getenv_names
            )
            if is_get or is_getenv:
                add_key(node.args[0])
    return reads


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
    actual = _project_runner_environment_reads()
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


def test_every_third_party_action_is_pinned_to_full_commit_sha() -> None:
    assert workflow_files()
    for workflow in workflow_files():
        for raw_line in workflow.read_text(encoding="utf-8").splitlines():
            stripped = raw_line.strip()
            if not stripped.startswith("uses:") and not stripped.startswith("- uses:"):
                continue
            reference = stripped.split("uses:", 1)[1].strip().split(" #", 1)[0].strip()
            if reference.startswith("./"):
                continue
            assert FULL_SHA_ACTION.fullmatch(reference), (
                f"{workflow.relative_to(ROOT)} contains a mutable or non-full action reference: {reference}"
            )


def test_uv_bootstrap_uses_immutable_setup_uv_not_pip_install() -> None:
    for workflow in workflow_files():
        content = workflow.read_text(encoding="utf-8")
        assert "pip install 'uv==" not in content
        assert 'uses: astral-sh/setup-uv@c771a70e6277c0a99b617c7a806ffedaca235ff9' in content or (
            workflow.name not in {"ci.yml", "dry-run.yml"}
        )


def test_dry_run_token_is_limited_to_main_source_verification_step() -> None:
    workflow = yaml.load((WORKFLOWS / "dry-run.yml").read_text(encoding="utf-8"),
                         Loader=yaml.BaseLoader)
    job = workflow["jobs"]["validate"]

    assert job["if"] == "github.ref == 'refs/heads/main'"
    assert "GITHUB_TOKEN" not in job.get("env", {})

    steps = job["steps"]
    token_steps = [step for step in steps if "GITHUB_TOKEN" in step.get("env", {})]
    assert len(token_steps) == 1
    verify_step = token_steps[0]
    assert verify_step["name"] == "Validate request and verify source (no GPU resources are created)"
    assert verify_step["env"]["GITHUB_TOKEN"] == "${{ github.token }}"
    assert "--target-repo \"$TARGET_REPO\"" in verify_step["run"]
    assert "--target-sha \"$TARGET_SHA\"" in verify_step["run"]

    token_step_index = steps.index(verify_step)
    assert all("GITHUB_TOKEN" not in step.get("env", {}) for step in steps[:token_step_index])


def test_runpod_image_publish_dispatch_is_main_only() -> None:
    workflow = yaml.load(
        (WORKFLOWS / "publish-runpod-canary.yml").read_text(encoding="utf-8"),
        Loader=yaml.BaseLoader,
    )
    assert "workflow_dispatch" in workflow["on"]

    publish = workflow["jobs"]["publish-image"]
    assert publish["if"] == (
        "github.event_name == 'workflow_dispatch' && "
        "github.ref == 'refs/heads/main'"
    )
    assert publish["permissions"]["packages"] == "write"

    pull_request_publish = workflow["jobs"]["publish"]
    assert pull_request_publish["if"] == "github.event_name == 'pull_request'"
    build = next(
        step for step in pull_request_publish["steps"]
        if step.get("uses", "").startswith("docker/build-push-action@")
    )
    assert build["with"]["push"] == "false"


def test_required_ci_checks_are_unique_and_report_for_pull_requests_and_merge_groups() -> None:
    def load(name: str) -> dict:
        path = WORKFLOWS / name
        return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)

    # The retired Gateway/Vercel/PostgreSQL workflows live under docs/archive and
    # are intentionally not part of the supported Sites + D1 product path.
    workflow_names = ("ci.yml", "project-checks-ci.yml")
    workflows = {name: load(name) for name in workflow_names}
    contexts = []

    for name, workflow in workflows.items():
        triggers = workflow["on"]
        assert "pull_request" in triggers, name
        assert triggers["merge_group"]["types"] == ["checks_requested"], name
        assert triggers["push"]["branches"] == ["main"], name
        if name == "project-checks-ci.yml":
            assert "paths" not in (triggers["pull_request"] or {}), name

    ci_jobs = workflows["ci.yml"]["jobs"]
    contexts.append(ci_jobs["reference-workload"]["name"])
    contexts.extend(f"Python {version}" for version in
                    ci_jobs["test"]["strategy"]["matrix"]["python-version"])
    contexts.append(ci_jobs["sites-worker"]["name"])
    contexts.append(workflows["project-checks-ci.yml"]["jobs"]["test"]["name"])
    assert len(contexts) == len(set(contexts)), contexts


def test_sites_d1_contract_runs_for_every_pull_request_and_merge_group() -> None:
    workflow = yaml.load((WORKFLOWS / "ci.yml").read_text(encoding="utf-8"),
                         Loader=yaml.BaseLoader)
    triggers = workflow["on"]
    assert "pull_request" in triggers
    assert triggers["merge_group"]["types"] == ["checks_requested"]
    assert triggers["push"]["branches"] == ["main"]
    assert "paths" not in triggers["pull_request"]

    sites_steps = workflow["jobs"]["sites-worker"]["steps"]
    commands = [step.get("run", "") for step in sites_steps]
    assert any("npm run validate" in command for command in commands)
    assert any("npm test" in command for command in commands)
