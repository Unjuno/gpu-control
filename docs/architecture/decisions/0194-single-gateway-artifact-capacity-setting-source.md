# ADR 0194: Use one Gateway artifact-capacity settings file

Status: accepted

## Context

The Gateway application read `GATEWAY_ARTIFACT_DIR` and
`GATEWAY_ARTIFACT_MIN_FREE_BYTES` from `gateway.env`, while the independent
systemd capacity monitor read the same keys from `capacity.env`. Both checked-in
examples repeated the assignments. The application could therefore write and
admit work against one path or reserve while the monitor checked another path
or threshold.

## Decision

`gateway/deploy/capacity.env.example` is the sole deployment-template owner of
the artifact root and minimum free-space reserve. The API, worker, recovery
supervisor, database check and migration units, and artifact-capacity monitor
all load `/etc/gpu-control/capacity.env`. The general `gateway.env.example`
does not declare either key. Keep the capacity file root-owned, mode `0600`,
without provider or database credentials; systemd loads it before changing to
the service identity.

The file name remains `capacity.env` to preserve the existing monitor install
path. On host rollout, operators must ensure that this file contains the same
artifact root and threshold previously used by Gateway services before
restarting updated units. No database migration or persisted run state changes.

## Consequences

- All Gateway Settings processes and the capacity monitor use the same
  filesystem identity and free-space threshold.
- Template inventory and systemd unit tests prevent duplicate ownership or a
  consumer silently omitting the shared file.
- Existing host configuration must be checked during rollout; this source
  change does not inspect or modify deployed files.
- The capacity monitor remains a distinct restricted systemd identity and
  retains its existing filesystem read-only behavior.
