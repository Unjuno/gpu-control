# ADR 0195: Share the read-only artifact filesystem probes

Status: accepted

## Context

The Gateway readiness path and its independent systemd capacity monitor each
checked whether the artifact root was a dedicated filesystem and independently
computed unprivileged free bytes. A change to one copy could make admission and
monitoring disagree. Their later checks intentionally differ: Gateway performs
a bounded write probe, while the restricted monitor must remain read-only.

## Decision

`gpu_gateway/artifact_filesystem.py` owns the shared read-only checks for
artifact-root symlink/directory status, dedicated-mount identity, and
unprivileged available-byte calculation. `artifacts.inspect_artifact_storage`
and `deploy/check_artifact_capacity.py` both call these functions and retain
their distinct result contracts. Gateway continues its own permission and
write-probe checks after the shared mount check. The capacity monitor does not
gain write access.

## Consequences

- The mount identity and `statvfs` calculations have one implementation.
- Existing readiness and journal event shapes remain caller-owned and stable.
- AST tests require both consumers to use the shared functions and reject a
  second direct `statvfs` implementation.
- The monitor remains a separate, read-only systemd service.
