-- A stopped source Sandbox is not evidence that Volumes or GPU resources are clean.
CREATE TABLE owner_runpod_source_stages (
  plan_id TEXT PRIMARY KEY REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
  source_commit TEXT NOT NULL CHECK (length(source_commit) = 40),
  sandbox_id TEXT NOT NULL,
  binding_json TEXT NOT NULL CHECK (json_valid(binding_json)),
  observed_at INTEGER NOT NULL CHECK (observed_at >= 0)
);
