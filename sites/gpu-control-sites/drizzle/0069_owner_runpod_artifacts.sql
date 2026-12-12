-- A durable reservation prevents two outputs from claiming the same path.
-- Uploading remains uncertain on interruption until the object is reconciled.
CREATE TABLE owner_runpod_artifacts (
  plan_id TEXT NOT NULL REFERENCES owner_runpod_execution_claims(plan_id),
  owner_id TEXT NOT NULL,
  plan_fingerprint TEXT NOT NULL CHECK (length(plan_fingerprint)=64),
  artifact_id TEXT NOT NULL CHECK (length(artifact_id)=64),
  path TEXT NOT NULL,
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 1 AND 1073741824),
  state TEXT NOT NULL CHECK (state IN ('uploading','ready')),
  created_at INTEGER NOT NULL,
  PRIMARY KEY(plan_id,artifact_id)
);
