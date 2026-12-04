from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping

from ..pricing import parse_positive_decimal
from ..validation import WorkloadRequest
from .runpod_errors import RunPodError
from .runpod_contracts import require_runpod_cloud


def require_memory_gb(value: object, *, minimum: int, error_message: str) -> int:
    """Validate a catalog GPU memory value while retaining caller policy errors."""
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise RunPodError(error_message)
    return value


@dataclass(frozen=True)
class RunPodCatalogOffer:
    """One validated GPU offer selected from the normalized RunPod catalog."""

    gpu_type_id: str
    cloud: str
    memory_gb: int
    hourly_price_usd: Decimal
    availability: str | None
    data_centers: tuple[Mapping[str, Any], ...]


def select_runpod_catalog_offer(
    catalog: Mapping[str, Any],
    request: WorkloadRequest,
    effective_policy: Mapping[str, Any],
    *,
    gpu_type_id: str,
    cloud: str,
    capacity_error_message: str = "RunPod GPU has no one-GPU capacity in the selected cloud",
) -> RunPodCatalogOffer:
    """Validate shared profile, GPU, price, capacity and global availability facts."""

    if not isinstance(effective_policy, Mapping):
        raise RunPodError("effective policy must be a mapping")
    cloud = require_runpod_cloud(cloud)
    if effective_policy.get("profile") != request.gpu_profile:
        raise RunPodError("effective policy profile does not match workload request")
    gpu_count = effective_policy.get("gpu_count")
    if type(gpu_count) is not int or gpu_count != 1:
        raise RunPodError("RunPod catalog pricing requires exactly one GPU")
    min_vram_gb = effective_policy.get("min_vram_gb")
    if type(min_vram_gb) is not int or min_vram_gb < 1:
        raise RunPodError("effective policy min_vram_gb must be a positive integer")

    gpus = catalog.get("gpus")
    if not isinstance(gpus, list):
        raise RunPodError("RunPod GPU catalog response is missing gpus")
    matches = [item for item in gpus if isinstance(item, Mapping) and item.get("id") == gpu_type_id]
    if len(matches) != 1:
        raise RunPodError("RunPod GPU catalog must contain exactly one requested GPU type")
    gpu = matches[0]

    memory = require_memory_gb(
        gpu.get("memory"),
        minimum=min_vram_gb,
        error_message="RunPod GPU memory does not satisfy the selected profile",
    )
    cloud_key = cloud.lower()
    if gpu.get(cloud_key) is not True:
        raise RunPodError(f"RunPod GPU is not offered in {cloud} cloud")
    prices = gpu.get("price")
    if not isinstance(prices, Mapping):
        raise RunPodError("RunPod GPU price must be an object")
    price = parse_positive_decimal(prices.get(cloud_key), "RunPod GPU price", error_type=RunPodError)
    capacity = gpu.get("maxCount")
    if not isinstance(capacity, Mapping):
        raise RunPodError("RunPod GPU maxCount must be an object")
    max_count = capacity.get(cloud_key)
    if isinstance(max_count, bool) or not isinstance(max_count, int) or max_count < 1:
        raise RunPodError(capacity_error_message)
    data_centers = gpu.get("dataCenters")
    if not isinstance(data_centers, list):
        raise RunPodError("RunPod GPU catalog dataCenters must be an array")

    return RunPodCatalogOffer(
        gpu_type_id=gpu_type_id,
        cloud=cloud,
        memory_gb=memory,
        hourly_price_usd=price,
        availability=gpu.get("availability") if isinstance(gpu.get("availability"), str) else None,
        data_centers=tuple(item for item in data_centers if isinstance(item, Mapping)),
    )
