-- A worker retry must never become a second execution. No TTL or automatic
-- deletion: an ambiguous claim remains fenced until explicitly reconciled.
CREATE TABLE owner_runpod_execution_claims (
  plan_id TEXT PRIMARY KEY REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  plan_fingerprint TEXT NOT NULL CHECK (length(plan_fingerprint) = 64),
  worker_fingerprint TEXT NOT NULL CHECK (length(worker_fingerprint) = 64),
  owner_binding_sha256 TEXT NOT NULL CHECK (length(owner_binding_sha256) = 64),
  registered_at INTEGER NOT NULL,
  claimed_at INTEGER,
  CHECK (claimed_at IS NULL OR claimed_at >= registered_at)
);
