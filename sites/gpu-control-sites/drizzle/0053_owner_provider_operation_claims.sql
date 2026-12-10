-- No expiry: an ambiguous provider operation must remain fenced against replay.
CREATE TABLE owner_provider_operation_claims (
  plan_id TEXT NOT NULL REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL,
  operation TEXT NOT NULL CHECK (operation IN ('kaggle_dataset_create', 'kaggle_kernel_push')),
  binding_sha256 TEXT NOT NULL CHECK (length(binding_sha256) = 64),
  dataset_id TEXT NOT NULL,
  dataset_version INTEGER,
  state TEXT NOT NULL CHECK (state IN ('claimed', 'sending', 'preflight_blocked', 'completed')),
  provider_version INTEGER CHECK (provider_version IS NULL OR provider_version >= 1),
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  PRIMARY KEY (plan_id, operation),
  CHECK ((operation = 'kaggle_dataset_create' AND dataset_version IS NULL) OR
         (operation = 'kaggle_kernel_push' AND dataset_version IS NOT NULL AND dataset_version >= 1)),
  CHECK ((state = 'completed' AND provider_version IS NOT NULL) OR
         (state <> 'completed' AND provider_version IS NULL))
);
