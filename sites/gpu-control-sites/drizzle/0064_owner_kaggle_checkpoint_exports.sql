-- Durable identity and reservation for an owner-bound checkpoint export.
-- A sending claim has no expiry: ambiguous external writes must not be retried.
CREATE TABLE owner_kaggle_checkpoint_exports (
  plan_id TEXT PRIMARY KEY REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64),
  binding_sha256 TEXT NOT NULL CHECK(length(binding_sha256)=64),
  source_sha TEXT NOT NULL CHECK(length(source_sha)=40),
  checkpoint_sha256 TEXT NOT NULL CHECK(length(checkpoint_sha256)=64),
  checkpoint_size INTEGER NOT NULL CHECK(checkpoint_size BETWEEN 1 AND 1073741824),
  repo_id TEXT NOT NULL CHECK(length(repo_id) BETWEEN 3 AND 256),
  reservation_id TEXT NOT NULL UNIQUE REFERENCES modal_compute_budget_reservations(run_id),
  state TEXT NOT NULL CHECK(state IN ('claimed','sending','completed')),
  receipt_json TEXT CHECK(receipt_json IS NULL OR length(receipt_json)<=2048),
  created_at INTEGER NOT NULL CHECK(created_at>=0),
  updated_at INTEGER NOT NULL CHECK(updated_at>=created_at),
  CHECK((state='completed' AND receipt_json IS NOT NULL) OR (state<>'completed' AND receipt_json IS NULL))
);
