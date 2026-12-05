from __future__ import annotations

import os
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator
from gpu_control.json_object import load_json_object
from gpu_control.hex import LOWERCASE_HEX_40_FRAGMENT, LOWERCASE_SHA256_FRAGMENT
from gpu_control.namespace_name import is_namespace_name
from .provider_identity import GATEWAY_PROVIDER_ID_FIELD_PATTERN
from .experiment_input_fields import (
    GATEWAY_RUNTIME_MAX_SECONDS,
    GATEWAY_RUNTIME_MIN_SECONDS,
)


class Workload(BaseModel):
    """Operator-owned manifest, never supplied by an MCP client."""
    model_config = ConfigDict(extra="forbid", frozen=True)
    provider: str = Field(pattern=GATEWAY_PROVIDER_ID_FIELD_PATTERN)
    image_id: str = ""
    image_digest: str = ""
    execution_profile: str = "general"
    source_revision: str = ""
    source_repository: str = ""
    source_sha: str = ""
    requires_gpu: bool = True
    argv: tuple[str, ...] = ()
    gpu: str = "T4"
    provider_resource_id: str | None = None
    provider_data_center_id: str | None = None
    # Explicit P4 compatibility requirements. None means unknown, never inferred.
    operating_system: str | None = None
    architecture: str | None = None
    gpu_count: int | None = Field(default=None, ge=1, le=16)
    minimum_vram_mib: int | None = Field(default=None, ge=1, le=1_048_576)
    network_requirement: str | None = Field(default=None, pattern=r"^(disabled|restricted|required)$")
    result_transport: str | None = Field(default=None, pattern=r"^(shared_filesystem|object_storage|database|stdout)$")
    max_result_bytes: int | None = Field(default=None, ge=1, le=1_073_741_824)
    cancellation_required: bool | None = None
    cleanup_proof_required: bool | None = None
    runtime_requirements: tuple[str, ...] = ()
    max_queue_wait_seconds: int | None = Field(default=None, ge=0, le=604800)
    cpu: float = Field(default=1, ge=0.125, le=8)
    memory_mib: int = Field(default=4096, ge=128, le=65536)
    max_runtime_seconds: int = Field(default=600, ge=GATEWAY_RUNTIME_MIN_SECONDS,
                                     le=GATEWAY_RUNTIME_MAX_SECONDS)
    max_cost_usd: Decimal = Field(default=Decimal("1"), gt=0, le=100)
    # Conservative ALL-IN compute quote; not a GPU-only advertised price.
    quoted_usd_per_hour: Decimal | None = Field(default=None, gt=0)
    quote_reference: str = ""
    quote_expires_at: int = 0
    parameter_schema: dict = Field(default_factory=lambda: {"type": "object", "additionalProperties": False})

    @model_validator(mode="after")
    def valid(self):
        from jsonschema import Draft202012Validator
        Draft202012Validator.check_schema(self.parameter_schema)
        def check_refs(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key in {"$ref", "$dynamicRef"} and (not isinstance(item, str) or not item.startswith("#")):
                        raise ValueError("External schema references are not allowed")
                    check_refs(item)
            elif isinstance(value, list):
                for item in value: check_refs(item)
        check_refs(self.parameter_schema)
        if self.parameter_schema.get("type") != "object":
            raise ValueError("parameter_schema must describe an object")
        if self.parameter_schema.get("additionalProperties") is not False:
            raise ValueError("parameter_schema must reject unknown parameters")
        if any(not isinstance(x, str) or not x or "\x00" in x for x in self.argv):
            raise ValueError("argv must contain nonempty NUL-free arguments")
        if (not isinstance(self.runtime_requirements, tuple) or
                any(not isinstance(item, str) or not item or item != item.strip() or
                    any(ord(char) < 32 or ord(char) == 127 for char in item)
                    for item in self.runtime_requirements) or
                len(set(self.runtime_requirements)) != len(self.runtime_requirements)):
            raise ValueError("runtime_requirements must be unique canonical strings")
        if self.provider == "modal":
            if not self.image_id.startswith("im-") or not self.argv or not self.source_revision:
                raise ValueError("Modal requires a prebuilt image ID, fixed argv and source revision")
        if self.execution_profile not in {"general", "smoke", "training"}:
            raise ValueError("execution_profile is unsupported")
        if self.provider == "local_cpu":
            if not re.fullmatch(LOWERCASE_SHA256_FRAGMENT, self.image_digest):
                raise ValueError("local_cpu requires an immutable image_digest")
            if self.requires_gpu:
                raise ValueError("local_cpu workload must not require a GPU")
            if self.execution_profile != "smoke":
                raise ValueError("local_cpu policy only supports the smoke profile")
        if bool(self.source_repository) != bool(self.source_sha):
            raise ValueError("source_repository and source_sha must be configured together")
        if self.provider == "runpod" and bool(self.provider_resource_id) != bool(self.provider_data_center_id):
            raise ValueError("RunPod resource and data-center IDs must be configured together")
        if self.provider in {"kaggle", "huggingface_space"}:
            if self.provider_resource_id is None or self.provider_data_center_id is not None:
                raise ValueError(f"{self.provider} requires one provider resource ID and no data-center ID")
            if not self.source_repository or not self.source_sha:
                raise ValueError(f"{self.provider} requires an immutable source repository and SHA")
        if self.provider == "huggingface_space" and re.fullmatch(LOWERCASE_HEX_40_FRAGMENT, self.source_revision) is None:
            raise ValueError("huggingface_space requires an immutable approved Space revision")
        for field_name, value in (("provider_resource_id", self.provider_resource_id),
                                  ("provider_data_center_id", self.provider_data_center_id)):
            if value is not None and (not isinstance(value, str) or not value or
                                      value != value.strip() or len(value) > 128 or
                                      any(ord(char) < 32 or ord(char) == 127 for char in value)):
                raise ValueError(f"{field_name} must be bounded canonical text")
        if self.source_repository and not is_namespace_name(self.source_repository):
            raise ValueError("source_repository must be owner/name")
        if self.source_sha and not re.fullmatch(LOWERCASE_HEX_40_FRAGMENT, self.source_sha):
            raise ValueError("source_sha must be a canonical full commit SHA")
        return self


@dataclass(frozen=True)
class WorkloadRegistrySource:
    """One immutable snapshot of the operator-selected workload registry source."""

    inline_json: str | None
    file_path: str | None

    @property
    def configured(self) -> bool:
        return bool(self.inline_json or self.file_path)

    def load(self) -> dict[str, Workload]:
        data = (load_json_object(self.inline_json, "workload registry") if self.inline_json else
                load_json_object(Path(self.file_path).read_text(), "workload registry") if self.file_path else
                {"demo": {"provider": "demo"}})
        if not isinstance(data, dict) or len(data) > 100:
            raise ValueError("workload registry must be an object with at most 100 entries")
        return {name: Workload.model_validate(value) for name, value in data.items()}


def workload_registry_source(environ=None) -> WorkloadRegistrySource:
    """Resolve the operator-owned registry source once for a readiness check."""
    environ = os.environ if environ is None else environ
    return WorkloadRegistrySource(
        inline_json=environ.get("GATEWAY_WORKLOADS_JSON"),
        file_path=environ.get("GATEWAY_WORKLOADS_FILE"),
    )


def load_workloads(source: WorkloadRegistrySource | None = None) -> dict[str, Workload]:
    """Load only operator-controlled configuration. No URL/file inputs from tools."""
    source = workload_registry_source() if source is None else source
    return source.load()
