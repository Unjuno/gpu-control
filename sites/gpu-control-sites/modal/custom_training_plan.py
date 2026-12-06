"""Validate a custom GPU plan against trusted, independently configured rates.

Signature/owner binding and the atomic monthly reservation are separate caller
responsibilities. A plan is not executable merely because it passes this check.
"""
import hashlib
import json
import re
import time
from provider_runtime.git_commit import is_git_commit_sha
from modal_resource_identity import OWNER_TRAINING_PROVIDER_RESOURCE_ID
from owner_training_readiness_contract import OWNER_TRAINING_READINESS_FIELDS
from provider_runtime.lowercase_hex import is_lowercase_hex


_ADAPTER_ENVIRONMENT_KEYS = (
    "OWNER_TRAINING_RUNTIME_IMAGE_ID", "OWNER_TRAINING_HOURLY_MICROUSD",
    "OWNER_TRAINING_QUOTE_EXPIRES_AT", "OWNER_TRAINING_STAGING_HOURLY_MICROUSD",
    "OWNER_TRAINING_MAX_RUNTIME_SECONDS", "OWNER_TRAINING_MAX_COST_MICROUSD",
    "OWNER_TRAINING_MONTHLY_MICROUSD", "OWNER_TRAINING_ADMISSION_ENABLED",
)
_PROFILE_INTEGER_PATTERN = re.compile(r"(?:0|[1-9][0-9]{0,11})")


def _profile_integer(value, *, accept_integer=False):
    """Parse the one canonical decimal form used by owner-profile settings."""
    if accept_integer and type(value) is int:
        return value
    if not isinstance(value, str) or _PROFILE_INTEGER_PATTERN.fullmatch(value) is None:
        return None
    return int(value)


def owner_training_adapter_environment(environ):
    """Project the owner-selected profile fields into the adapter function."""
    return {key: environ[key] for key in _ADAPTER_ENVIRONMENT_KEYS if key in environ}


def owner_training_admission_enabled(environ):
    """Use one fail-closed parser for the owner-selected execution gate."""
    return environ.get("OWNER_TRAINING_ADMISSION_ENABLED") == "true"


def owner_training_profile_settings(environ, *, control_plane_sha):
    """Parse adapter-owned settings once for readiness and exact-plan validation."""
    return {"image_id": environ.get("OWNER_TRAINING_RUNTIME_IMAGE_ID", ""),
            "hourly_microusd": _profile_integer(environ.get("OWNER_TRAINING_HOURLY_MICROUSD", "")),
            "staging_hourly_microusd": _profile_integer(environ.get("OWNER_TRAINING_STAGING_HOURLY_MICROUSD", "")),
            "quote_expires_at": _profile_integer(environ.get("OWNER_TRAINING_QUOTE_EXPIRES_AT", "")),
            "max_runtime_seconds": _profile_integer(environ.get("OWNER_TRAINING_MAX_RUNTIME_SECONDS", "")),
            "max_cost_microusd": _profile_integer(environ.get("OWNER_TRAINING_MAX_COST_MICROUSD", "")),
            "monthly_microusd": _profile_integer(environ.get("OWNER_TRAINING_MONTHLY_MICROUSD", "")),
            "control_plane_sha": control_plane_sha}


def owner_training_profile_status(config, *, admission_enabled, now=None):
    """Return only coarse readiness for the runtime profile pinned by the adapter."""
    now = int(time.time()) if now is None else now
    config = config if isinstance(config, dict) else {}
    hourly = _profile_integer(config.get("hourly_microusd"), accept_integer=True)
    staging_hourly = _profile_integer(config.get("staging_hourly_microusd"), accept_integer=True)
    quote_expires = _profile_integer(config.get("quote_expires_at"), accept_integer=True)
    max_runtime = _profile_integer(config.get("max_runtime_seconds"), accept_integer=True)
    max_cost = _profile_integer(config.get("max_cost_microusd"), accept_integer=True)
    monthly = _profile_integer(config.get("monthly_microusd"), accept_integer=True)
    profile_configured = (
        isinstance(config.get("image_id"), str) and re.fullmatch(r"im-[A-Za-z0-9]{8,128}", config["image_id"]) is not None and
        hourly is not None and 1 <= hourly <= 1_000_000_000 and
        staging_hourly is not None and 1 <= staging_hourly <= 1_000_000_000 and
        quote_expires is not None and now < quote_expires <= now + 30 * 86400 and
        max_runtime is not None and 120 <= max_runtime <= 3000 and
        max_cost is not None and 1 <= max_cost <= 1_000_000 and
        monthly is not None and 1 <= monthly <= 30_000_000
    )
    admission_enabled = admission_enabled is True
    control_plane_configured = is_git_commit_sha(config.get("control_plane_sha"))
    blocker = None if profile_configured and control_plane_configured and admission_enabled else (
        "OWNER_TRAINING_PROFILE_NOT_CONFIGURED" if not profile_configured else
        "TRAINING_AUTHORIZATION_NOT_CONFIGURED" if not control_plane_configured else
        "OWNER_TRAINING_ADMISSION_DISABLED")
    profile_fingerprint = None
    if profile_configured and control_plane_configured:
        fields = ("image_id", "hourly_microusd", "staging_hourly_microusd", "quote_expires_at",
                  "max_runtime_seconds", "max_cost_microusd", "monthly_microusd", "control_plane_sha")
        canonical = json.dumps([config[field] for field in fields], separators=(",", ":"))
        profile_fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
    result = {"profile_configured": profile_configured,
            "control_plane_configured": control_plane_configured,
            "admission_enabled": admission_enabled,
            "profile_fingerprint": profile_fingerprint,
            "ready": profile_configured and control_plane_configured and admission_enabled,
            "blocker": blocker}
    if set(result) != set(OWNER_TRAINING_READINESS_FIELDS):
        raise AssertionError("owner training readiness contract drift")
    return result


def validate_custom_command(command):
    """Allow only the manifest-derived Python entrypoint form."""
    if not isinstance(command, list) or len(command) != 2:
        raise ValueError("invalid_command")
    entrypoint = command[1]
    if (command[0] != "python" or not isinstance(entrypoint, str) or len(entrypoint) > 240 or
            not entrypoint.endswith(".py") or entrypoint.startswith("/") or
            any(not part or part in (".", "..") or re.fullmatch(r"[A-Za-z0-9_.-]+", part) is None
                for part in entrypoint.split("/"))):
        raise ValueError("invalid_command")
    return entrypoint


def validate_output_paths(outputs):
    if (not isinstance(outputs, list) or len(outputs) > 16 or
            any(not isinstance(value, str) for value in outputs) or len(set(outputs)) != len(outputs)):
        raise ValueError("training_manifest_mismatch")
    for value in outputs:
        if (not isinstance(value, str) or len(value) > 240 or value.startswith("/") or "*" in value or
                any(not part or part in {".", ".."} or re.fullmatch(r"[A-Za-z0-9_.-]+", part) is None
                    for part in value.split("/")) or
                not (value == "metrics.json" or re.search(r"(^|/)(checkpoint|checkpoints)(/|$)", value, re.I) or
                     value.startswith("artifacts/") and len(value.split("/")) >= 2)):
            raise ValueError("training_manifest_mismatch")
    if ("metrics.json" not in outputs or
            not any(re.search(r"(^|/)(checkpoint|checkpoints)(/|$)", output, re.IGNORECASE)
                    for output in outputs)):
        raise ValueError("training_manifest_mismatch")
    return [output for output in outputs if output.startswith("artifacts/")]


def validate_custom_plan(plan, *, image_id, hourly_microusd, quote_expires_at, gpu,
                         manifest, lock_sha256, staging_hourly_microusd, max_runtime_seconds,
                         max_cost_ceiling_microusd, monthly_microusd, control_plane_sha, now=None):
    keys = {"execution_kind", "run_id", "registration_id", "execution_spec_id", "repository", "commit", "command",
            "manifest", "manifest_sha256", "lock_sha256", "dependencies_lock", "image_id", "image_digest",
            "provider", "provider_resource_id", "gpu", "gpu_count",
            "runtime_seconds", "max_cost_microusd", "hourly_microusd", "quote_expires_at",
            "estimated_cost_microusd", "monthly_budget_microusd", "task", "control_plane_sha",
            "staging_hourly_microusd", "staging_runtime_seconds", "staging_cpu_cores", "staging_memory_mib"}
    if not isinstance(plan, dict) or set(plan) != keys:
        raise ValueError("invalid_plan")
    for key in ("run_id", "registration_id", "execution_spec_id"):
        if not isinstance(plan[key], str) or not is_lowercase_hex(plan[key], 32):
            raise ValueError("invalid_plan")
    if (not is_git_commit_sha(plan["commit"]) or
            not isinstance(plan["repository"], str) or
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}", plan["repository"]) is None or
            plan["repository"].split("/")[1] in (".", "..")):
        raise ValueError("invalid_source")
    if (not is_git_commit_sha(control_plane_sha) or
            plan.get("control_plane_sha") != control_plane_sha):
        raise ValueError("training_control_plane_mismatch")
    command = plan["command"]
    # The public execution contract chooses a repository-relative Python entry
    # point. Do not let an agent or caller replace it with shell, an interpreter
    # flag, or an arbitrary command vector.
    validate_custom_command(command)
    if (plan["execution_kind"] != "owner_selected_python" or not isinstance(manifest, dict) or
            set(manifest) != {"dependencies_lock", "entrypoint", "gpu_profiles", "outputs",
                              "python_version", "schema_version", "task"} or
            plan["manifest"] != manifest or
            manifest.get("schema_version") != 1 or manifest.get("task") not in {"train", "evaluate"} or
            manifest.get("python_version") not in {"3.11", "3.12"} or
            not isinstance(manifest.get("gpu_profiles"), list) or
            any(profile not in {"T4", "L4"} for profile in manifest["gpu_profiles"]) or
            not isinstance(manifest.get("outputs"), list) or
            not isinstance(plan["manifest_sha256"], str) or
            not is_lowercase_hex(plan["manifest_sha256"], 64) or
            not isinstance(lock_sha256, str) or not is_lowercase_hex(lock_sha256, 64) or
            plan["lock_sha256"] != lock_sha256 or
            not isinstance(plan["dependencies_lock"], str) or
            plan["dependencies_lock"] != manifest.get("dependencies_lock") or
            command != ["python", manifest.get("entrypoint")] or
            plan["gpu"] not in manifest.get("gpu_profiles", []) or plan["task"] != manifest["task"]):
        raise ValueError("training_manifest_mismatch")
    validate_output_paths(manifest["outputs"])
    if (not isinstance(image_id, str) or re.fullmatch(r"im-[A-Za-z0-9]{8,128}", image_id) is None or
            plan["image_id"] != image_id or plan["image_digest"] != image_id or
            plan["provider"] != "modal" or
            plan["provider_resource_id"] != OWNER_TRAINING_PROVIDER_RESOURCE_ID or
            gpu not in {"L4", "T4"} or plan["gpu"] != gpu or
            type(plan["gpu_count"]) is not int or plan["gpu_count"] != 1):
        raise ValueError("training_profile_mismatch")
    now = int(time.time()) if now is None else now
    if (type(hourly_microusd) is not int or not 1 <= hourly_microusd <= 1_000_000_000 or
            type(quote_expires_at) is not int or not now < quote_expires_at <= now + 30 * 86400 or
            type(plan["hourly_microusd"]) is not int or plan["hourly_microusd"] != hourly_microusd or
            type(plan["quote_expires_at"]) is not int or plan["quote_expires_at"] != quote_expires_at):
        raise ValueError("training_quote_invalid")
    runtime, budget = plan["runtime_seconds"], plan["max_cost_microusd"]
    # Rate must cover all Sandbox components, not just the GPU. Reserve ten
    # percent margin and 600 seconds for startup, matching the worker's gate.
    if (type(max_runtime_seconds) is not int or not 120 <= max_runtime_seconds <= 3000 or
            type(max_cost_ceiling_microusd) is not int or not 1 <= max_cost_ceiling_microusd <= 1_000_000 or
            type(monthly_microusd) is not int or not 1 <= monthly_microusd <= 30_000_000 or
            type(staging_hourly_microusd) is not int or not 1 <= staging_hourly_microusd <= 1_000_000_000 or
            type(runtime) is not int or not 120 <= runtime <= min(3000, max_runtime_seconds) or
            type(budget) is not int or not 1 <= budget <= min(1_000_000, max_cost_ceiling_microusd) or
            type(plan.get("monthly_budget_microusd")) is not int or plan["monthly_budget_microusd"] != monthly_microusd or
            plan.get("staging_hourly_microusd") != staging_hourly_microusd or
            plan.get("staging_runtime_seconds") != 300 or plan.get("staging_cpu_cores") != 1 or
            plan.get("staging_memory_mib") != 1024 or
            plan.get("task") not in {"train", "evaluate"} or
            type(plan.get("estimated_cost_microusd")) is not int or
            plan["estimated_cost_microusd"] !=
              (hourly_microusd * (runtime + 300) + staging_hourly_microusd * 300 + 3239) // 3240 or
            plan["estimated_cost_microusd"] > budget or
            hourly_microusd * (runtime + 300) + staging_hourly_microusd * 300 > budget * 3240):
        raise ValueError("training_budget_invalid")
