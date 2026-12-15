-- A separate one-shot read operation. Existing upload claims and history are
-- untouched; a claim does not prove provider verification or Sandbox cleanup.
CREATE TABLE owner_kaggle_dataset_verifications (
  plan_id TEXT PRIMARY KEY REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
  binding_sha256 TEXT NOT NULL CHECK (length(binding_sha256) = 64),
  dataset_id TEXT NOT NULL,
  dataset_version INTEGER NOT NULL CHECK (dataset_version = 1),
  state TEXT NOT NULL CHECK (state IN ('claimed', 'sending', 'verified', 'uncertain')),
  created_at INTEGER NOT NULL CHECK (created_at >= 0),
  updated_at INTEGER NOT NULL CHECK (updated_at >= created_at)
);
