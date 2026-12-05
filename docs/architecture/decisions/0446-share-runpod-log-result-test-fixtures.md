# ADR 0446: Share RunPod log-result test fixtures

The successful and malformed RunPod log-result suites duplicated the same
completion challenge, URL-safe marker encoder, and fixed test identity values.
Keep these shared fixtures in `tests/runpod_log_result_test_support.py` and
import them from both suites. Keep successful payload construction and
malformed-input generation local to the suites that own those scenarios. An
architecture test enforces the shared owner and the v2 completion-key identity.
The change affects test setup only.
