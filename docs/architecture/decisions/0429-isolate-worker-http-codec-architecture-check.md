# ADR 0429: Isolate Worker HTTP codec architecture checks

The Worker architecture checker enforced that external HTTP response streams
use the bounded response-body owner and that strict JSON decoding is
centralized in `json_codec.js`. These constraints cover response-size bounds,
UTF-8 handling, and JSON parsing across provider adapters and request
boundaries.

Move those assertions into `worker-http-codec-architecture-check.mjs` and keep
them invoked by the existing architecture-check command. The contract and
runtime behavior remain unchanged; the checks now have a focused owner.
