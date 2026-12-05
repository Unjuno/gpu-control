# ADR 0424: Isolate the Worker configuration ownership check

`check-worker-architecture.mjs` had accumulated the Worker graph check,
dispatch boundaries, identity and codec ownership, configuration discovery,
artifact boundaries, and strict JSON constraints in one executable script.
The configuration ownership portion also contained a small source scanner
whose syntax cases were embedded in the larger integration check.

Move scalar-setting ownership verification into
`worker-environment-ownership-check.mjs`. That module owns contract loading,
source discovery, contract-to-runtime/document reconciliation, and the
computed-key allowlist check. The top-level architecture checker still invokes
it, so CI coverage is unchanged; focused tests now exercise the scanner at its
own boundary. This is a test/maintenance module split only and does not alter
runtime configuration, recognized settings, or provider behavior.
