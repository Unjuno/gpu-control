# ADR 0447: Share RunPod training-result test fixture across transports

The RunPod log parser and network-volume result reader tests used the same
synthetic Orbitune training-result payload, source SHA, and workload ID. Keep
these protocol-level fixture values in
`tests/runpod_training_result_test_support.py` and import them from both
transport suites. Log completion challenges and marker encoding remain
log-specific; S3 completion signing and retrieval remain network-volume
specific. Each suite retains its own transport behavior and failure cases. An
architecture contract enforces one payload and identity owner. No production
protocol or provider behavior changes.
