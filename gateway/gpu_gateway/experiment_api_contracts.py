"""Stable input models, response vocabulary, and envelope for experiment tools."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from gpu_control.hex import (
    LOWERCASE_HEX_32_PATTERN,
    LOWERCASE_HEX_40_PATTERN,
    LOWERCASE_HEX_64_PATTERN,
)
from gpu_control.namespace_name import NAMESPACE_NAME_FIELD_PATTERN
from .artifact_identity import ARTIFACT_ID_FIELD_PATTERN
from .run_state import GatewayRunState
from .experiment_input_fields import (
    IDEMPOTENCY_KEY_MAX_LENGTH,
    IDEMPOTENCY_KEY_MIN_LENGTH,
    IDEMPOTENCY_KEY_PATTERN,
    GATEWAY_RUNTIME_MAX_SECONDS,
    GATEWAY_RUNTIME_MIN_SECONDS,
    MAX_COST_USD_PATTERN,
    WORKLOAD_ID_MAX_LENGTH,
    WORKLOAD_ID_MIN_LENGTH,
)




class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class EmptyInput(StrictInput):
    pass


class PrepareInput(StrictInput):
    repository: str = Field(pattern=NAMESPACE_NAME_FIELD_PATTERN)
    commit: str = Field(pattern=LOWERCASE_HEX_40_PATTERN)
    workload: str = Field(min_length=WORKLOAD_ID_MIN_LENGTH,
                          max_length=WORKLOAD_ID_MAX_LENGTH)
    parameters: dict = Field(default_factory=dict)
    runtime_seconds: int = Field(default=300, ge=GATEWAY_RUNTIME_MIN_SECONDS,
                                 le=GATEWAY_RUNTIME_MAX_SECONDS)
    max_cost_usd: str = Field(default="0.00", pattern=MAX_COST_USD_PATTERN)
    resource_policy: Literal["free_first"] = "free_first"
    requires_gpu: bool | None = None
    idempotency_key: str = Field(min_length=IDEMPOTENCY_KEY_MIN_LENGTH,
                                 max_length=IDEMPOTENCY_KEY_MAX_LENGTH,
                                 pattern=IDEMPOTENCY_KEY_PATTERN)


class RunInput(StrictInput):
    run_id: str = Field(pattern=LOWERCASE_HEX_32_PATTERN)


class ArtifactInput(RunInput):
    artifact_id: str = Field(min_length=1, max_length=128, pattern=ARTIFACT_ID_FIELD_PATTERN)
    offset: int = Field(default=0, ge=0)
    length: int = Field(default=18 * 1024, ge=1, le=24 * 1024)


class SubmitInput(RunInput):
    plan_fingerprint: str = Field(pattern=LOWERCASE_HEX_64_PATTERN)


class ListInput(StrictInput):
    limit: int = Field(default=20, ge=1, le=50)
    cursor: str | None = Field(default=None, max_length=512)
    workload: str | None = Field(default=None, min_length=WORKLOAD_ID_MIN_LENGTH,
                                 max_length=WORKLOAD_ID_MAX_LENGTH)
    repository: str | None = Field(default=None, pattern=NAMESPACE_NAME_FIELD_PATTERN)
    state: GatewayRunState | None = None
    created_after: int | None = Field(default=None, ge=0)
    created_before: int | None = Field(default=None, ge=0)


def envelope(*, status: str, summary: str, machine_state: dict,
             next_actions: list[str], blocker: str | None = None, **extra) -> dict:
    """Build the versioned envelope shared by all experiment-tool operations."""
    return {"schema_version": 2, "status": status, "human_summary": summary,
            "machine_state": machine_state, "next_allowed_actions": next_actions,
            "blocking_reason": blocker, **extra}


STATE_SUMMARY = {
    "awaiting_approval": "実行計画は準備できました。承認が必要です。",
    "authorized": "登録済みlocal CPU policyでこのsmoke planは事前許可されています。",
    "approved": "実行計画は承認済みで、workerの受付を待っています。",
    "queued": "実験をキューに登録しました。",
    "submitting": "workerが実行環境を開始しています。",
    "submit_unknown": "開始結果を確認できません。再送せず、既存の実行を照合しています。",
    "running": "実験を実行中です。",
    "succeeded": "実験が終了しました。結果を取得できます。",
    "failed": "実験が失敗しました。結果と実行状態を確認してください。",
    "cancelled": "実験を停止しました。",
    "expired": "実行前に承認または価格情報の期限が切れました。",
}
