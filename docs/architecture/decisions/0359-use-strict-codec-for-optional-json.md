# ADR 0359: Use the strict codec for optional JSON reads

## Status

Accepted

## Context

After nullable decoding moved to `json_codec.js`, multiple Worker modules still
wrapped native `JSON.parse` in catch-and-null or catch-and-ignore paths. Those
paths covered persisted plans, provider observations, receipts, OAuth
redirects, authorization snapshots, and bounded account-evidence text. The
individual consumers intentionally map invalid data to different public
outcomes, but their syntax and duplicate-key policy should be shared.

## Decision

Use `parseJsonTextOrNull` for optional or nullable Worker JSON text reads. Keep
record-size bounds, schema checks, and error mapping in each owning module.
Where callers require a public error for invalid JSON, they translate the
returned `null` locally. Direct `parseJsonText` remains appropriate when the
caller deliberately maps syntax failures to its own error. A provider handle
whose malformed JSON must throw remains a throwing read.

The Worker architecture check enumerates these nullable-decoder consumers and
requires them to depend on the shared codec.

## Consequences

- Optional JSON readers consistently reject duplicate decoded object keys.
- Provider/owner authorization and lifecycle policy remain consumer-owned.
- Existing bounds and caller-visible error codes are retained.
- Deliberately throwing JSON reads keep their error semantics.
