"""Read the fixed MAP workload profile once for the Modal runtime."""
import os
import re
from provider_runtime.git_commit import is_git_commit_sha
from provider_runtime.lowercase_hex import is_lowercase_hex
from map_training_identity import (
    MAP_CHECKPOINT_READER_FUNCTION_NAME, MAP_CHECKPOINT_VOLUME_NAME,
    MAP_CORPUS_VOLUME_NAME, MAP_TRAINING_APP_NAME, MAP_TRAINING_FUNCTION_NAME,
    MAP_TRAINING_PROVIDER_RESOURCE_ID,
)


_RUNTIME_KEYS = (
    "MAP_TRAINING_SOURCE_SHA", "MAP_TRAINING_MODAL_IMAGE_ID", "MAP_TRAINING_IMAGE_DIGEST",
    "MAP_TRAINING_RUNTIME_SECONDS", "MAP_TRAINING_HOURLY_MICROUSD",
    "MAP_TRAINING_QUOTE_EXPIRES_AT",
)
_ADAPTER_ENVIRONMENT_KEYS = (
    *_RUNTIME_KEYS,
    "MAP_TRAINING_ADMISSION_ENABLED", "MAP_TRAINING_CONTROL_PLANE_SHA",
)


def map_training_adapter_environment(environ=None):
    """Project only MAP profile settings required by the adapter function."""
    environ = os.environ if environ is None else environ
    return {key: environ[key] for key in _ADAPTER_ENVIRONMENT_KEYS if key in environ}


def map_training_profile_settings(environ=None):
    environ = os.environ if environ is None else environ
    try:
        source_sha = environ["MAP_TRAINING_SOURCE_SHA"]
        image_id = environ.get("MAP_TRAINING_MODAL_IMAGE_ID")
        image_digest = image_id or environ["MAP_TRAINING_IMAGE_DIGEST"]
        runtime_seconds = int(environ["MAP_TRAINING_RUNTIME_SECONDS"])
        hourly_microusd = int(environ["MAP_TRAINING_HOURLY_MICROUSD"])
        quote_expires_at = int(environ["MAP_TRAINING_QUOTE_EXPIRES_AT"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("map_training_profile_invalid") from exc
    image_digest_valid = (
        isinstance(image_digest, str) and
        (re.fullmatch(r"im-[A-Za-z0-9]{8,128}", image_digest) is not None
         if image_id else image_digest.startswith("sha256:") and is_lowercase_hex(image_digest[7:], 64))
    )
    if (not is_git_commit_sha(source_sha) or
            not image_digest_valid or
            runtime_seconds != 120):
        raise ValueError("map_training_profile_invalid")
    return {
        "source_sha": source_sha,
        "image_id": image_id,
        "image_digest": image_digest,
        "runtime_seconds": runtime_seconds,
        "hourly_microusd": hourly_microusd,
        "quote_expires_at": quote_expires_at,
        "runtime_environment": {key: environ[key] for key in _RUNTIME_KEYS if key in environ},
    }


def map_training_admission_enabled(environ=None):
    """Read the MAP submission gate once; unset or non-literal values fail closed."""
    environ = os.environ if environ is None else environ
    return environ.get("MAP_TRAINING_ADMISSION_ENABLED") == "true"


def map_training_control_plane_sha(environ=None):
    """Return only the canonical control-plane identity used by MAP authorization."""
    environ = os.environ if environ is None else environ
    value = environ.get("MAP_TRAINING_CONTROL_PLANE_SHA", "")
    return value if is_git_commit_sha(value) else ""


def map_image_source_sha(environ=None):
    """Read the immutable source identity baked into the MAP image."""
    environ = os.environ if environ is None else environ
    value = environ.get("MAP_IMAGE_SOURCE_SHA", "")
    return value if is_git_commit_sha(value) else ""
