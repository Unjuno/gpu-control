# ADR 0208: Use the generated namespace/name contract in Gateway

Status: accepted

## Context

Gateway plan, artifact, MCP input, and workload source repository boundaries
repeated the same `namespace/name` grammar already owned by the generated
Python core, Sites Worker, and Modal provider-runtime contract. This left one
runtime package able to drift. The JSON Schema pattern uses a lookahead that
Pydantic's Rust regex engine does not support.

## Decision

Gateway runtime validation consumes `gpu_control.namespace_name.is_namespace_name`;
Pydantic fields consume a generated, Rust-regex-compatible anchored field
pattern derived from the same contract. The strict JSON Schema pattern remains
unchanged for MCP schemas. GitHub-specific validation and path-component
grammars remain separate where their accepted language differs.

## Consequences

- Gateway and other runtimes share one broad `namespace/name` grammar.
- Exact end-of-input behavior is tested for Python runtime and Pydantic input
  boundaries.
- The generated-file check now covers the field-specific Pydantic pattern.
- No stored value, migration, provider behavior, or deployment changed.
