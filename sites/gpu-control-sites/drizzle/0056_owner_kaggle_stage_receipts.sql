-- Immutable owner-bound stage evidence. This does not claim or send a provider job.
CREATE TABLE owner_kaggle_stage_receipts (
  plan_id TEXT PRIMARY KEY REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
  dataset_binding_sha256 TEXT NOT NULL CHECK (length(dataset_binding_sha256) = 64),
  binding_json TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
