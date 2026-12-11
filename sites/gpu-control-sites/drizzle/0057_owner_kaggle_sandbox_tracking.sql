-- Immutable intent and observed lifecycle for each owner-bound control Sandbox.
CREATE TABLE owner_kaggle_sandboxes (
  plan_id TEXT NOT NULL REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL,
  operation TEXT NOT NULL CHECK (operation IN ('kaggle_dataset_create', 'kaggle_kernel_push')),
  binding_sha256 TEXT NOT NULL CHECK (length(binding_sha256) = 64),
  sandbox_id TEXT,
  stopped_at INTEGER,
  PRIMARY KEY (plan_id, operation)
);
