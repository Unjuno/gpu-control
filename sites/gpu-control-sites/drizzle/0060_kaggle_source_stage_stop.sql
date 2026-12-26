-- Stopping one source-stage Sandbox does not establish Volume, Dataset or GPU cleanup.
CREATE TABLE owner_kaggle_stage_stops (
  plan_id TEXT PRIMARY KEY REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
  sandbox_id TEXT NOT NULL,
  source_commit TEXT NOT NULL CHECK (length(source_commit) = 40),
  observed_at INTEGER NOT NULL CHECK (observed_at >= 0)
);
