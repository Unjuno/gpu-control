-- A provider terminal observation is not resource deletion or cost settlement.
CREATE TABLE owner_kaggle_kernel_observations (
  plan_id TEXT PRIMARY KEY REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL CHECK (length(fingerprint)=64),
  binding_sha256 TEXT NOT NULL CHECK (length(binding_sha256)=64),
  provider_version INTEGER NOT NULL CHECK (provider_version=1),
  provider_state TEXT NOT NULL CHECK (provider_state IN ('queued','pending','running','complete','error','cancelled')),
  observed_at INTEGER NOT NULL CHECK (observed_at>=0)
);
