"""Canonical Gateway OAuth scopes and their user-facing descriptions."""

EXPERIMENTS_READ = "experiments:read"
EXPERIMENTS_RUN = "experiments:run"
EXPERIMENTS_CANCEL = "experiments:cancel"
OFFLINE_ACCESS = "offline_access"

GATEWAY_SCOPES = (EXPERIMENTS_READ, EXPERIMENTS_RUN, EXPERIMENTS_CANCEL)
LOCAL_OAUTH_SCOPES = (*GATEWAY_SCOPES, OFFLINE_ACCESS)

SCOPE_DESCRIPTIONS = {
    EXPERIMENTS_READ: "View experiment plans, status, results and artifacts",
    EXPERIMENTS_RUN: "Prepare and submit registered experiments",
    EXPERIMENTS_CANCEL: "Cancel your experiments",
    OFFLINE_ACCESS: "Keep this connection active with refresh tokens",
}
