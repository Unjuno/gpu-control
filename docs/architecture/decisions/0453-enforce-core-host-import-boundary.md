# ADR 0453: Enforce the reusable-core host import boundary

The reusable `gpu_control` package must not depend on Gateway, Sites host, or
separately packaged provider-runtime modules. The previous boundary test
covered only direct imports of Gateway and provider runtime, despite its
broader stated intent, and could not see literal dynamic loaders. Reuse one
root-aware AST scanner for static and detectable literal dynamic imports, and
enforce all three forbidden host roots. This is a source-level architecture
guard, not a sandbox guarantee; runtime behavior is unchanged.
