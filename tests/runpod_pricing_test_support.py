from __future__ import annotations

from decimal import Decimal

from gpu_control.pricing import PricingVerificationResult


def verified_runpod_pricing(**overrides):  # type: ignore[no-untyped-def]
    values = {
        "provider": "runpod",
        "gpu_profile": "cheap-24gb",
        "provider_resource_id": "synthetic-offer-3090",
        "hourly_price_usd": Decimal("0.34"),
        "verification_reference": "pricing-check:synthetic-123",
        "verified_at_utc": "2026-08-22T16:00:00Z",
        "valid_until_utc": "2026-08-22T16:15:00Z",
        "price_verified": True,
        "availability_verified": True,
    }
    values.update(overrides)
    return PricingVerificationResult(**values)
