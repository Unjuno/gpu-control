-- Immutable staging receipts. An interrupted upload stays uncertain and is
-- never silently replaced. This migration does not enable a provider route.
CREATE TABLE owner_runpod_inputs (
  plan_id TEXT NOT NULL REFERENCES owner_runpod_execution_claims(plan_id),
  owner_id TEXT NOT NULL,
  plan_fingerprint TEXT NOT NULL CHECK (length(plan_fingerprint)=64),
  worker_fingerprint TEXT NOT NULL CHECK (length(worker_fingerprint)=64),
  kind TEXT NOT NULL CHECK (kind IN ('source','wheelhouse')),
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 1 AND 2148532224),
  state TEXT NOT NULL CHECK (state IN ('uploading','ready')),
  created_at INTEGER NOT NULL,
  PRIMARY KEY(plan_id,kind)
);
