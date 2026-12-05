# ADR 0443: Split Kaggle result-capture tests by lifecycle owner

`KaggleBackend` keeps submission, quota checks, reconciliation, and provider
observation, while `KaggleResultCapture` owns output retrieval, validation,
result projection, and optional private artifact publication (ADR 0439). The
Gateway integration test module still mixed those two test responsibilities.

Keep setup that is genuinely shared by both test modules in
`kaggle_backend_test_support.py`. Keep submission and lifecycle contracts in
`test_kaggle_backend.py`; move output and artifact-capture contracts to
`test_kaggle_result_capture.py`. Assign both focused modules exactly once in
provider-runtime CI. An AST contract keeps the capture cases in their named
owner and the shared setup builders in one support module. This changes test
ownership only and preserves behavior.
