"""Gateway readiness policy and its stable response projection."""
from __future__ import annotations

import time

from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from .admission import load_local_cpu_policy, local_cpu_workload_blocker
from .artifacts import inspect_artifact_storage
from .health import heartbeat_age, heartbeat_is_fresh
from .migrations import SCHEMA_VERSION, schema_version
from .store import control


def gateway_readiness_response(*, configuration_error, service, auth, settings):
    """Evaluate durable Gateway readiness without starting or mutating work.

    Liveness remains independent. The check reads current database migration
    and worker heartbeats, validates the registered provider/workload graph,
    and applies local CPU artifact/admission requirements when that route is
    enabled. It never runs migrations or starts compute.
    """
    if configuration_error or service is None or auth is None:
        return JSONResponse({"ready": False, "database": False, "migration": False,
                             "worker": False, "supervisor": False, "registry": False,
                             "authentication": False,
                             "local_cpu_storage_required": False,
                             "local_cpu_admission_required": False,
                             "local_cpu_admission_ready": None,
                             "local_cpu_admission_blockers": [],
                             "artifact_storage": None}, status_code=503)
    database_ok = False
    migration_ok = False
    worker_ok = False
    supervisor_ok = False
    heartbeat_age_seconds = None
    supervisor_heartbeat_age_seconds = None
    schema = None
    try:
        with service.store.engine.connect() as connection:
            schema = connection.execute(select(schema_version.c.version).where(
                schema_version.c.id == 1)).scalar_one_or_none()
            heartbeat = connection.execute(select(control.c.worker_seen_at).where(
                control.c.id == 1)).scalar_one_or_none()
            supervisor_heartbeat = connection.execute(select(control.c.supervisor_seen_at).where(
                control.c.id == 1)).scalar_one_or_none()
        database_ok = heartbeat is not None
        migration_ok = schema == SCHEMA_VERSION
        now = int(time.time())
        heartbeat_age_seconds = heartbeat_age(now, heartbeat)
        supervisor_heartbeat_age_seconds = heartbeat_age(now, supervisor_heartbeat)
        worker_ok = heartbeat_is_fresh(now, heartbeat)
        supervisor_ok = heartbeat_is_fresh(now, supervisor_heartbeat)
    except SQLAlchemyError:
        pass
    registry = getattr(service, "registry", None)
    workloads = getattr(service, "workloads", None)
    registry_ok = (isinstance(registry, dict) and bool(registry) and
                   all(name == getattr(entry, "name", None) and
                       callable(getattr(entry, "enabled", None)) and
                       callable(getattr(entry, "factory", None))
                       for name, entry in registry.items()) and
                   isinstance(workloads, dict) and bool(workloads) and
                   all(getattr(workload, "provider", None) in registry
                       for workload in workloads.values()))
    enabled_workloads = 0
    local_cpu_storage_required = False
    local_cpu_admission_ready = None
    local_cpu_admission_blockers = []
    if registry_ok:
        try:
            active_workloads = [
                (name, workload) for name, workload in workloads.items()
                if registry[workload.provider].enabled(settings)
            ]
            enabled_workloads = len(active_workloads)
            local_cpu_storage_required = any(
                workload.provider == "local_cpu" for _, workload in active_workloads)
        except Exception:
            registry_ok = False
    artifact_storage = None
    artifact_storage_ok = True
    if local_cpu_storage_required:
        artifact_storage = inspect_artifact_storage(
            settings.artifact_dir, settings.artifact_min_free_bytes)
        artifact_storage_ok = artifact_storage["available"]
        local_cpu_admission_ready = True
        try:
            policy = load_local_cpu_policy()
            for name, workload in active_workloads:
                if workload.provider == "local_cpu":
                    blocker = local_cpu_workload_blocker(name, workload, policy, int(time.time()))
                    if blocker is not None:
                        local_cpu_admission_blockers.append({"workload": name, "reason": blocker})
        except (OSError, ValueError, TypeError):
            local_cpu_admission_blockers.append({"workload": None, "reason": "LOCAL_CPU_POLICY_INVALID"})
        local_cpu_admission_ready = not local_cpu_admission_blockers
    try:
        authentication_ok = bool(auth.configured())
    except Exception:
        authentication_ok = False
    ready = (database_ok and migration_ok and worker_ok and supervisor_ok and registry_ok and
             enabled_workloads > 0 and authentication_ok and artifact_storage_ok and
             local_cpu_admission_ready is not False)
    return JSONResponse({"ready": ready, "database": database_ok,
                         "migration": migration_ok, "schema_version": schema,
                         "worker": worker_ok, "worker_heartbeat_age_seconds": heartbeat_age_seconds,
                         "supervisor": supervisor_ok,
                         "supervisor_heartbeat_age_seconds": supervisor_heartbeat_age_seconds,
                         "registry": registry_ok, "enabled_workloads": enabled_workloads,
                         "authentication": authentication_ok,
                         "local_cpu_storage_required": local_cpu_storage_required,
                         "local_cpu_admission_required": local_cpu_storage_required,
                         "local_cpu_admission_ready": local_cpu_admission_ready,
                         "local_cpu_admission_blockers": local_cpu_admission_blockers,
                         "artifact_storage": artifact_storage},
                        status_code=200 if ready else 503)
