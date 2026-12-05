# ADR 0427: Isolate Worker cryptography architecture checks

The composite Worker architecture checker enforced ownership for Base64 and
base64url encoding, GitHub user-token syntax, encrypted-token validation,
PKCE, secure random generation, and byte-to-hex encoding. These rules protect
security-sensitive encoding and identity contracts, but their focused failure
context was obscured by the large composite checker.

Move the assertions into `worker-crypto-architecture-check.mjs` and keep the
existing architecture-check entrypoint invoking them. The assertion set and
runtime behavior remain unchanged; this gives cryptographic ownership rules a
focused maintenance boundary without adding a runtime module.
