# ADR 0445: Share RunPod HTTP response test doubles

The RunPod v1 and v2 HTTP-client test modules duplicated the same context-
managed response fake and raw-byte subclass. Keep those transport test doubles
in `tests/runpod_http_test_support.py` and import them from both protocol
suites. This mirrors the production `RunPodHttpTransport` boundary without
combining the version-specific request paths, status fields, payload schemas,
or client assertions. An architecture test ensures both fakes have one owner.
The change affects test setup only.
