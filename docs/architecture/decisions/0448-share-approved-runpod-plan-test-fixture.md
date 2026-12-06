# ADR 0448: Share the approved RunPod plan test fixture

The execution-plan persistence, provider-adapter contract, and result tests
constructed the same synthetic approved RunPod plan. Keep its source, image,
pricing, runtime, and authorization evidence in
`tests/runpod_approved_plan_test_support.py`; the three consumers import that
builder while retaining their own contract assertions. The result-capture
fixture remains separate because it represents a different test identity and
configuration. An architecture contract enforces one owner. Production plan
validation and provider behavior are unchanged.
