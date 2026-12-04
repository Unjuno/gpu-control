"""Pure parsing of the reviewed Kaggle CLI GPU quota response shapes."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_FLOOR
import re
from typing import Mapping


def _duration_seconds(value: object) -> int | None:
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"\d+(?:\.\d+)?s", value):
        return int(float(value[:-1]))
    return None


def _displayed_remaining_seconds(value: object) -> int | None:
    """Conservative lower bound for the CLI's two-decimal duration display."""
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"(\d+(?:\.\d{1,2})?)([smhd])", value)
    if match is None:
        return None
    factors = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    try:
        displayed = Decimal(match.group(1)) * factors[match.group(2)]
    except InvalidOperation:
        return None
    # Kaggle formats quota hours to two decimals. Subtract half one display
    # unit before flooring so rounding can never inflate our usable estimate.
    rounding_error = Decimal("0.005") * factors[match.group(2)]
    return max(0, int((displayed - rounding_error).to_integral_value(rounding=ROUND_FLOOR)))


def remaining_gpu_seconds(payload: object) -> int | None:
    """Accept reviewed CLI JSON shapes and reject everything else as unknown."""
    if isinstance(payload, list):
        rows = [item for item in payload if isinstance(item, Mapping) and
                str(item.get("resource", "")).strip().lower() == "gpu"]
        if len(rows) != 1:
            return None
        return _displayed_remaining_seconds(rows[0].get("remaining"))
    if not isinstance(payload, Mapping):
        return None
    gpu = payload.get("gpu")
    if isinstance(gpu, Mapping):
        direct = _duration_seconds(gpu.get("remainingSeconds"))
        if direct is not None:
            return direct
    for key, value in payload.items():
        if isinstance(value, Mapping):
            label = " ".join(str(value.get(name, "")) for name in ("type", "name", "acceleratorType"))
            if "gpu" in (str(key) + " " + label).lower():
                total = _duration_seconds(value.get("totalTimeAllowed"))
                used = _duration_seconds(value.get("timeUsed"))
                if total is not None and used is not None:
                    return max(0, total - used)
            nested = remaining_gpu_seconds(value)
            if nested is not None:
                return nested
        elif isinstance(value, list):
            for item in value:
                nested = remaining_gpu_seconds(item)
                if nested is not None:
                    return nested
    return None
