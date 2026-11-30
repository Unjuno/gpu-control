from decimal import Decimal

import pytest

from gpu_control.capabilities import (
    CostBreakdown,
    CostClassification,
    OverageBehavior,
    QuotaEvidence,
)
from gpu_control.selection import SelectionBlocker, select_candidate
from _selection_support import NOW, evidence, requirements


def test_zero_cost_selection_rejects_credit_backed_candidate() -> None:
    credit = evidence(cost_classification=CostClassification.CREDIT_BACKED,
                      costs=CostBreakdown(
                          accelerator_usd=Decimal("0.40"), cpu_usd=Decimal("0.01"),
                          memory_usd=Decimal("0.01"), storage_usd=Decimal("0"),
                          egress_usd=Decimal("0"), other_usd=Decimal("0"),
                      ))

    result = select_candidate(requirements(), [credit], now_utc=NOW,
                              max_cost_usd=Decimal("0"))

    assert result.selected is None
    assert result.blocking_reason is SelectionBlocker.QUOTA_UNKNOWN
    assert "QUOTA_UNKNOWN" in result.rejected[0].reasons

def test_zero_cost_selection_accepts_credit_covered_gross_cost_with_hard_net_cap() -> None:
    credit = evidence(
        cost_classification=CostClassification.CREDIT_BACKED,
        costs=CostBreakdown(
            accelerator_usd=Decimal("0.10"), cpu_usd=Decimal("0.01"),
            memory_usd=Decimal("0.01"), storage_usd=Decimal("0"),
            egress_usd=Decimal("0"), other_usd=Decimal("0"),
        ),
        quota_evidence=QuotaEvidence(
            remaining_usage_usd=Decimal("0.12"), remaining_credits_usd=Decimal("0.12"),
            covered_components=("accelerator_usd", "cpu_usd", "memory_usd"),
            evidence_reference="workspace-billing-snapshot:abc123",
            observed_at_utc="2026-10-28T00:00:00Z",
            valid_until_utc="2026-10-28T01:00:00Z",
        ),
        hard_spend_cap_enforced=True,
        overage_behavior=OverageBehavior.STOPS,
    )

    result = select_candidate(requirements(), [credit], now_utc=NOW,
                              max_cost_usd=Decimal("0"))

    assert result.selected is credit
    assert result.blocking_reason is None

@pytest.mark.parametrize("hard_cap,overage", [
    (None, OverageBehavior.STOPS),
    (False, OverageBehavior.STOPS),
    (True, OverageBehavior.UNKNOWN),
    (True, OverageBehavior.CHARGED),
])
def test_credit_covered_zero_cost_requires_enforced_stop_on_overage(hard_cap, overage) -> None:
    candidate = evidence(
        cost_classification=CostClassification.CREDIT_BACKED,
        quota_evidence=QuotaEvidence(
            remaining_usage_usd=Decimal("0.12"), remaining_credits_usd=Decimal("0.12"),
            covered_components=("accelerator_usd", "cpu_usd", "memory_usd"),
            evidence_reference="workspace-billing-snapshot:abc123",
            observed_at_utc="2026-10-28T00:00:00Z",
            valid_until_utc="2026-10-28T01:00:00Z",
        ),
        hard_spend_cap_enforced=hard_cap,
        overage_behavior=overage,
    )

    result = select_candidate(requirements(), [candidate], now_utc=NOW,
                              max_cost_usd=Decimal("0"))

    assert result.selected is None
    assert result.blocking_reason is SelectionBlocker.QUOTA_UNKNOWN
    assert "QUOTA_UNKNOWN" in result.rejected[0].reasons

@pytest.mark.parametrize("credits,usage,expires", [
    ("0.11", "0.12", "2026-10-28T01:00:00Z"),
    ("0.12", "0.11", "2026-10-28T01:00:00Z"),
    ("0.12", "0.12", "2026-10-28T00:30:00Z"),
])
def test_zero_cost_selection_rejects_insufficient_or_expired_quota(credits, usage, expires) -> None:
    credit = evidence(
        cost_classification=CostClassification.CREDIT_BACKED,
        costs=CostBreakdown(
            accelerator_usd=Decimal("0.10"), cpu_usd=Decimal("0.01"),
            memory_usd=Decimal("0.01"), storage_usd=Decimal("0"),
            egress_usd=Decimal("0"), other_usd=Decimal("0"),
        ),
        quota_evidence=QuotaEvidence(
            remaining_usage_usd=Decimal(usage), remaining_credits_usd=Decimal(credits),
            covered_components=("accelerator_usd", "cpu_usd", "memory_usd"),
            evidence_reference="workspace-billing-snapshot:abc123",
            observed_at_utc="2026-10-28T00:00:00Z",
            valid_until_utc=expires,
        ),
        hard_spend_cap_enforced=True,
        overage_behavior=OverageBehavior.STOPS,
    )

    result = select_candidate(requirements(), [credit], now_utc=NOW,
                              max_cost_usd=Decimal("0"))

    assert result.selected is None
    assert result.blocking_reason is SelectionBlocker.QUOTA_UNKNOWN
    assert "QUOTA_UNKNOWN" in result.rejected[0].reasons

def test_credit_backed_selection_does_not_assume_egress_is_credit_eligible() -> None:
    candidate = evidence(
        cost_classification=CostClassification.CREDIT_BACKED,
        costs=CostBreakdown(
            accelerator_usd=Decimal("0.10"), cpu_usd=Decimal("0.01"),
            memory_usd=Decimal("0.01"), storage_usd=Decimal("0"),
            egress_usd=Decimal("0.02"), other_usd=Decimal("0"),
        ),
        quota_evidence=QuotaEvidence(
            remaining_usage_usd=Decimal("0.14"), remaining_credits_usd=Decimal("0.12"),
            covered_components=("accelerator_usd", "cpu_usd", "memory_usd"),
            evidence_reference="workspace-billing-snapshot:abc123",
            observed_at_utc="2026-10-28T00:00:00Z",
            valid_until_utc="2026-10-28T01:00:00Z",
        ),
        hard_spend_cap_enforced=True,
        overage_behavior=OverageBehavior.STOPS,
    )

    result = select_candidate(requirements(), [candidate], now_utc=NOW,
                              max_cost_usd=Decimal("0"))

    assert result.selected is None
    assert result.rejected[0].reasons == ("ZERO_COST_NOT_PROVEN",)

def test_unknown_quota_is_reported_before_free_gpu_unavailable() -> None:
    unknown = evidence(
        cost_classification=CostClassification.UNKNOWN,
        costs=CostBreakdown(),
        hard_spend_cap_enforced=None,
        overage_behavior=OverageBehavior.UNKNOWN,
    )

    result = select_candidate(requirements(), [unknown], now_utc=NOW,
                              max_cost_usd=Decimal("0"))

    assert result.selected is None
    assert result.blocking_reason is SelectionBlocker.QUOTA_UNKNOWN
    assert "QUOTA_UNKNOWN" in result.rejected[0].reasons

def test_incomplete_provider_inventory_never_selects_a_known_partial_candidate() -> None:
    known = evidence()
    result = select_candidate(
        requirements(), [known], now_utc=NOW, max_cost_usd=Decimal("0"),
        free_first=True, inventory_complete=False,
    )
    assert result.selected is None
    assert result.blocking_reason.value == "PROVIDER_EVIDENCE_UNAVAILABLE"

def test_complete_inventory_without_free_gpu_reports_free_gpu_unavailable() -> None:
    result = select_candidate(
        requirements(), [], now_utc=NOW, max_cost_usd=Decimal("0"),
        free_first=True, inventory_complete=True,
    )

    assert result.selected is None
    assert result.blocking_reason.value == "FREE_GPU_UNAVAILABLE"

def test_zero_cost_first_orders_proven_free_before_paid_candidates() -> None:
    free = evidence(
        provider="provider-free", resource_id="free-gpu",
        cost_classification=CostClassification.FREE_QUOTA,
        costs=CostBreakdown(
            accelerator_usd=Decimal("0"), cpu_usd=Decimal("0"),
            memory_usd=Decimal("0"), storage_usd=Decimal("0"),
            egress_usd=Decimal("0"), other_usd=Decimal("0"),
        ),
        quota_evidence=QuotaEvidence(
            remaining_usage_usd=Decimal("0"), remaining_credits_usd=Decimal("0"),
            covered_components=("accelerator_usd", "cpu_usd", "memory_usd",
                                "storage_usd", "egress_usd", "other_usd"),
            evidence_reference="provider-quota:fixture",
            observed_at_utc="2026-10-28T00:00:00Z",
            valid_until_utc="2026-10-28T01:00:00Z",
        ),
    )
    paid = evidence(provider="provider-paid", resource_id="paid-gpu")

    result = select_candidate(requirements(), [paid, free], now_utc=NOW,
                              max_cost_usd=Decimal("1.00"), free_first=True)

    assert result.selected is free
    assert result.rejected == ()

def test_free_first_does_not_prioritize_a_quota_candidate_with_positive_cost() -> None:
    quota_candidate = evidence(
        provider="provider-quota", resource_id="quota-gpu",
        cost_classification=CostClassification.FREE_QUOTA,
        costs=CostBreakdown(
            accelerator_usd=Decimal("0.40"), cpu_usd=Decimal("0.01"),
            memory_usd=Decimal("0.01"), storage_usd=Decimal("0"),
            egress_usd=Decimal("0"), other_usd=Decimal("0"),
        ),
        quota_evidence=QuotaEvidence(
            remaining_usage_usd=Decimal("0.42"), remaining_credits_usd=Decimal("0.42"),
            covered_components=("accelerator_usd", "cpu_usd", "memory_usd",
                                "storage_usd", "egress_usd", "other_usd"),
            evidence_reference="provider-quota:fixture",
            observed_at_utc="2026-10-28T00:00:00Z",
            valid_until_utc="2026-10-28T01:00:00Z",
        ),
    )
    lower_cost_paid = evidence(
        provider="provider-paid", resource_id="paid-gpu",
        costs=CostBreakdown(
            accelerator_usd=Decimal("0.05"), cpu_usd=Decimal("0.01"),
            memory_usd=Decimal("0.01"), storage_usd=Decimal("0"),
            egress_usd=Decimal("0"), other_usd=Decimal("0"),
        ),
    )

    result = select_candidate(requirements(), [quota_candidate, lower_cost_paid],
                              now_utc=NOW, max_cost_usd=Decimal("1.00"), free_first=True)

    assert result.selected is lower_cost_paid

def test_zero_cost_request_rejects_positive_cost_even_when_quota_covers_it() -> None:
    costs = CostBreakdown(
        accelerator_usd=Decimal("0.40"), cpu_usd=Decimal("0.01"),
        memory_usd=Decimal("0.01"), storage_usd=Decimal("0"),
        egress_usd=Decimal("0"), other_usd=Decimal("0"),
    )
    candidate = evidence(
        provider="provider-quota", resource_id="quota-gpu",
        cost_classification=CostClassification.FREE_QUOTA, costs=costs,
        quota_evidence=QuotaEvidence(
            remaining_usage_usd=Decimal("0.42"),
            remaining_credits_usd=Decimal("0"),
            covered_components=("accelerator_usd", "cpu_usd", "memory_usd",
                                "storage_usd", "egress_usd", "other_usd"),
            evidence_reference="provider-quota:fixture",
            observed_at_utc="2026-10-28T00:00:00Z",
            valid_until_utc="2026-10-28T01:00:00Z",
        ),
    )

    result = select_candidate(requirements(), [candidate], now_utc=NOW,
                              max_cost_usd=Decimal("0"), free_first=True)

    assert result.selected is None
    assert result.blocking_reason is SelectionBlocker.FREE_GPU_UNAVAILABLE
    assert "ZERO_COST_NOT_PROVEN" in result.rejected[0].reasons

def test_rejects_expired_evidence_and_cost_above_ceiling() -> None:
    expired = evidence(provider="provider-expired", resource_id="expired",
                       valid_until_utc="2026-10-28T00:30:00Z")
    over_budget = evidence(provider="provider-costly", resource_id="costly")

    result = select_candidate(requirements(), [expired, over_budget], now_utc=NOW,
                              max_cost_usd=Decimal("0.05"))

    assert result.selected is None
    assert result.rejected[0].reasons == ("EVIDENCE_EXPIRED", "COST_LIMIT_EXCEEDED")
    assert result.rejected[1].reasons == ("COST_LIMIT_EXCEEDED",)
    assert result.blocking_reason is SelectionBlocker.NO_COMPATIBLE_PROVIDER

