from pathlib import Path
import re

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
FULL_SHA_ACTION = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$")


def workflow_files() -> list[Path]:
    return sorted([*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")])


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


def test_github_token_is_only_env_scoped_to_source_verify_and_sanitized_issue_report() -> None:
    env_token_scopes = []
    docker_login_token_scopes = []
    for path in workflow_files():
        workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        for (job_name, scope_kind, scope_name), env in _env_inventory(workflow).items():
            if "GITHUB_TOKEN" in env:
                env_token_scopes.append((path.name, job_name, scope_kind, scope_name, env["GITHUB_TOKEN"]))
        for job_name, job in workflow.get("jobs", {}).items():
            for step in job.get("steps", []):
                if step.get("uses", "").startswith("docker/login-action@"):
                    docker_login_token_scopes.append((path.name, job_name, step.get("with", {}).get("password")))

    assert env_token_scopes == [
        ("dry-run.yml", "validate", "step", "Validate request and verify source (no GPU resources are created)", "${{ github.token }}"),
        ("project-checks.yml", "report", "step", "Publish sanitized result from a separate runner", "${{ github.token }}"),
    ]
    assert docker_login_token_scopes == [
        ("publish-map-training.yml", "publish", "${{ secrets.GITHUB_TOKEN }}"),
        ("publish-runpod-canary.yml", "publish-image", "${{ secrets.GITHUB_TOKEN }}"),
    ]


def test_map_image_publish_is_manual_main_only_and_uses_package_scoped_token() -> None:
    workflow = yaml.load(
        (WORKFLOWS / "publish-map-training.yml").read_text(encoding="utf-8"),
        Loader=yaml.BaseLoader,
    )
    assert "workflow_dispatch" in workflow["on"]
    assert "push" not in workflow["on"]
    publish = workflow["jobs"]["publish"]
    assert publish["if"] == "github.ref == 'refs/heads/main'"
    assert publish["permissions"] == {"contents": "read", "packages": "write"}
    assert publish["env"]["MAP_SOURCE_REVISION"] == "d32ae5ba1df27f2c93915b68e78ce67a60254c64"
    assert publish["env"]["MAP_PYTHON_BASE"].startswith("python@sha256:")
    checkouts = [step for step in publish["steps"] if step.get("uses", "").startswith("actions/checkout@")]
    assert checkouts and all(step["with"]["persist-credentials"] == "false" for step in checkouts)


def test_project_check_report_token_is_separate_from_credential_free_execution() -> None:
    workflow = yaml.load(
        (WORKFLOWS / "project-checks.yml").read_text(encoding="utf-8"),
        Loader=yaml.BaseLoader,
    )
    report = workflow["jobs"]["report"]
    execute = workflow["jobs"]["execute"]
    assert report["permissions"] == {"contents": "read", "issues": "write"}
    assert not any("GITHUB_TOKEN" in step.get("env", {}) for step in execute["steps"])
    assert not any("GITHUB_TOKEN" in step.get("env", {}) for step in workflow["jobs"]["authorize"]["steps"])
    authorize_guard = workflow["jobs"]["authorize"]["if"]
    assert "github.event.comment.user.id == 241447786" in authorize_guard
    assert "github.event.issue.number == 48" in authorize_guard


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


def test_runpod_canary_checkouts_do_not_persist_github_credentials() -> None:
    workflow = yaml.load(
        (WORKFLOWS / "publish-runpod-canary.yml").read_text(encoding="utf-8"),
        Loader=yaml.BaseLoader,
    )
    for job_name in ("publish", "publish-image"):
        checkouts = [
            step for step in workflow["jobs"][job_name]["steps"]
            if step.get("uses", "").startswith("actions/checkout@")
        ]
        assert len(checkouts) == 1
        assert checkouts[0]["with"]["persist-credentials"] == "false"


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
