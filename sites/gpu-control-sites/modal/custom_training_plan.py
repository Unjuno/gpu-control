"""Validate a custom GPU plan against trusted, independently configured rates.

Signature/owner binding and the atomic monthly reservation are separate caller
responsibilities. A plan is not executable merely because it passes this check.
"""
import hashlib
import json
import re
import time

RECOVERABLE_CHECKPOINT_FAILURES = frozenset({
    'TRAINING_RUNTIME_LIMIT', 'TRAINING_OUTPUT_INVALID',
    'TRAINING_METRICS_MISSING', 'TRAINING_PROCESS_SIGNALED',
})


def owner_training_admission_enabled(environ):
    """Use one fail-closed parser for the owner-selected execution gate."""
    return environ.get("OWNER_TRAINING_ADMISSION_ENABLED") == "true"


def owner_training_profile_settings(environ):
    """Parse adapter-owned settings once for readiness and exact-plan validation."""
    def integer(name):
        value = environ.get(name, "")
        if not isinstance(value, str) or re.fullmatch(r"(?:0|[1-9][0-9]{0,11})", value) is None:
            return None
        return int(value)

    return {"image_id": environ.get("OWNER_TRAINING_RUNTIME_IMAGE_ID", ""),
            "python_version": environ.get("OWNER_TRAINING_RUNTIME_PYTHON_VERSION", ""),
            "hourly_microusd": integer("OWNER_TRAINING_HOURLY_MICROUSD"),
            "staging_hourly_microusd": integer("OWNER_TRAINING_STAGING_HOURLY_MICROUSD"),
            "quote_expires_at": integer("OWNER_TRAINING_QUOTE_EXPIRES_AT"),
            "max_runtime_seconds": integer("OWNER_TRAINING_MAX_RUNTIME_SECONDS"),
            "max_cost_microusd": integer("OWNER_TRAINING_MAX_COST_MICROUSD"),
            "monthly_microusd": integer("OWNER_TRAINING_MONTHLY_MICROUSD"),
            "control_plane_sha": environ.get("MAP_TRAINING_CONTROL_PLANE_SHA", "")}


def owner_training_profile_status(config, *, admission_enabled, now=None):
    """Return only coarse readiness for the runtime profile pinned by the adapter."""
    now = int(time.time()) if now is None else now
    def integer(value):
        if type(value) is int:
            return value
        if isinstance(value, str) and re.fullmatch(r"(?:0|[1-9][0-9]{0,11})", value):
            return int(value)
        return None

    config = config if isinstance(config, dict) else {}
    hourly = integer(config.get("hourly_microusd"))
    staging_hourly = integer(config.get("staging_hourly_microusd"))
    quote_expires = integer(config.get("quote_expires_at"))
    max_runtime = integer(config.get("max_runtime_seconds"))
    max_cost = integer(config.get("max_cost_microusd"))
    monthly = integer(config.get("monthly_microusd"))
    profile_configured = (
        isinstance(config.get("image_id"), str) and re.fullmatch(r"im-[A-Za-z0-9]{8,128}", config["image_id"]) is not None and
        isinstance(config.get("python_version"), str) and config["python_version"] in {"3.11", "3.12"} and
        hourly is not None and 1 <= hourly <= 1_000_000_000 and
        staging_hourly is not None and 1 <= staging_hourly <= 1_000_000_000 and
        quote_expires is not None and now < quote_expires <= now + 30 * 86400 and
        max_runtime is not None and 120 <= max_runtime <= 3000 and
        max_cost is not None and 1 <= max_cost <= 1_000_000 and
        monthly is not None and 1 <= monthly <= 30_000_000
    )
    admission_enabled = admission_enabled is True
    control_plane_configured = isinstance(config.get("control_plane_sha"), str) and re.fullmatch(
        r"[0-9a-f]{40}", config["control_plane_sha"]) is not None
    blocker = None if profile_configured and control_plane_configured and admission_enabled else (
        "OWNER_TRAINING_PROFILE_NOT_CONFIGURED" if not profile_configured else
        "TRAINING_AUTHORIZATION_NOT_CONFIGURED" if not control_plane_configured else
        "OWNER_TRAINING_ADMISSION_DISABLED")
    profile_fingerprint = None
    if profile_configured and control_plane_configured:
        fields = ("image_id", "python_version", "hourly_microusd", "staging_hourly_microusd", "quote_expires_at",
                  "max_runtime_seconds", "max_cost_microusd", "monthly_microusd", "control_plane_sha")
        canonical = json.dumps([config[field] for field in fields], separators=(",", ":"))
        profile_fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
    return {"profile_configured": profile_configured,
            "control_plane_configured": control_plane_configured,
            "admission_enabled": admission_enabled,
            "profile_fingerprint": profile_fingerprint,
            "ready": profile_configured and control_plane_configured and admission_enabled,
            "blocker": blocker}


def validate_custom_command(command, *, allow_arguments=False):
    """Allow only the manifest-derived Python entrypoint form."""
    if (type(allow_arguments) is not bool or not isinstance(command, list) or
            not 2 <= len(command) <= (18 if allow_arguments else 2)):
        raise ValueError("invalid_command")
    if any(not isinstance(arg, str) or not arg or len(arg.encode('utf-8')) > 256 or
           any(ord(char) < 32 or ord(char) == 127 for char in arg) for arg in command[2:]):
        raise ValueError('invalid_command')
    entrypoint = command[1]
    if (command[0] != "python" or not isinstance(entrypoint, str) or len(entrypoint) > 240 or
            not entrypoint.endswith(".py") or entrypoint.startswith("/") or
            any(not part or part in (".", "..") or re.fullmatch(r"[A-Za-z0-9_.-]+", part) is None
                for part in entrypoint.split("/"))):
        raise ValueError("invalid_command")
    return entrypoint


def validate_output_paths(outputs, *, require_checkpoint=True):
    if (type(require_checkpoint) is not bool or not isinstance(outputs, list) or len(outputs) > 16 or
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
            require_checkpoint and not any(re.search(r"(^|/)(checkpoint|checkpoints)(/|$)", output, re.IGNORECASE)
                    for output in outputs)):
        raise ValueError("training_manifest_mismatch")
    return [output for output in outputs if output.startswith("artifacts/")]


def validate_custom_plan(plan, *, image_id, python_version, hourly_microusd, quote_expires_at, gpu,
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
        if not isinstance(plan[key], str) or re.fullmatch(r"[a-f0-9]{32}", plan[key]) is None:
            raise ValueError("invalid_plan")
    if (not isinstance(plan["commit"], str) or re.fullmatch(r"[a-f0-9]{40}", plan["commit"]) is None or
            not isinstance(plan["repository"], str) or
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}", plan["repository"]) is None or
            plan["repository"].split("/")[1] in (".", "..")):
        raise ValueError("invalid_source")
    if (not isinstance(control_plane_sha, str) or re.fullmatch(r"[0-9a-f]{40}", control_plane_sha) is None or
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
            manifest.get("python_version") != python_version or
            not isinstance(manifest.get("gpu_profiles"), list) or
            any(profile not in {"T4", "L4"} for profile in manifest["gpu_profiles"]) or
            not isinstance(manifest.get("outputs"), list) or
            not isinstance(plan["manifest_sha256"], str) or
            re.fullmatch(r"[0-9a-f]{64}", plan["manifest_sha256"]) is None or
            not isinstance(lock_sha256, str) or re.fullmatch(r"[0-9a-f]{64}", lock_sha256) is None or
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
            plan["provider_resource_id"] != "gpu-control-provider-adapter/owner_training" or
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
            plan.get("staging_runtime_seconds") != 600 or plan.get("staging_cpu_cores") != 1 or
            plan.get("staging_memory_mib") != 1024 or
            plan.get("task") not in {"train", "evaluate"} or
            type(plan.get("estimated_cost_microusd")) is not int or
            plan["estimated_cost_microusd"] !=
              (hourly_microusd * (runtime + 300) + staging_hourly_microusd * 600 + 3239) // 3240 or
            plan["estimated_cost_microusd"] > budget or
            hourly_microusd * (runtime + 300) + staging_hourly_microusd * 600 > budget * 3240):
        raise ValueError("training_budget_invalid")
