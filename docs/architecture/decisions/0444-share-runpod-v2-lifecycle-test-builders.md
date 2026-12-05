# ADR 0444: Share RunPod v2 lifecycle test builders

The RunPod adapter, compensating-reconciliation, and reconciliation test suites
each defined the same published-image evidence, network-volume evidence, and
offline S3 transport fake. The v2 protocol suite also carried the same digest
and completion-secret constants. Keep those stable v2 fixtures in
`tests/runpod_v2_test_support.py`, alongside the existing shared v2 plan
builder, and make the suites import them directly.

Completion launch fixtures remain distinct: their key identifiers name
different v2 and v3 completion contracts. RunPod v1 fixtures also remain
separate because they use different repository and volume identities. An AST
architecture contract enforces the common fixture owner, and a local value
check protects the two completion-key identifiers. This reorganizes test-only
setup and does not change provider behavior.
