-- An owner-bound compute receipt. Retained inputs, accounting, dispatch
-- leases, and historical training_plans.cleanup_confirmed_at are unchanged.
CREATE TABLE owner_kaggle_compute_releases (
  plan_id TEXT NOT NULL REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL CHECK (length(fingerprint)=64),
  dataset_binding TEXT NOT NULL CHECK (length(dataset_binding)=64),
  kernel_binding TEXT NOT NULL CHECK (length(kernel_binding)=64),
  provider_version INTEGER NOT NULL CHECK (provider_version=1),
  kernel_observed_at INTEGER NOT NULL CHECK (kernel_observed_at>=0),
  metrics_sha256 TEXT NOT NULL CHECK (length(metrics_sha256)=64),
  reserved_gpu_seconds INTEGER NOT NULL CHECK (reserved_gpu_seconds=0),
  checked_at INTEGER NOT NULL CHECK (checked_at>=kernel_observed_at),
  PRIMARY KEY (plan_id, kernel_observed_at)
);
