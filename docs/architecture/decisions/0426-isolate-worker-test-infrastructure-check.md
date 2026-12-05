# ADR 0426: Isolate Worker test-infrastructure checks

The Worker architecture checker included test-only rules for migrated SQLite
fixtures and canonical JSON/signature serialization. These rules govern test
infrastructure, not Worker runtime module boundaries, and have different
contributors and failure context.

Move them to `worker-test-infrastructure-check.mjs` and keep the existing
architecture-check command invoking them. The suite still rejects local SQLite
setups that bypass applied migrations and duplicate canonical serializers.
No runtime or test behavior changes; this gives D1 fixture and signing-test
maintenance a focused owner.
