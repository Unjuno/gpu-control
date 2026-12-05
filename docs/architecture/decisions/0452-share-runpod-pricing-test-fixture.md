# ADR 0452: Share RunPod pricing evidence across core tests

Execution-plan validation and pricing tests built the same synthetic verified
RunPod price evidence, including identity, price, verification window, and
availability claims. Keep this evidence in
`tests/runpod_pricing_test_support.py`; consumers retain their own execution
and pricing assertions and override only fields relevant to each case. An
architecture contract enforces the single fixture owner. Production pricing
validation is unchanged.
