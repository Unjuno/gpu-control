-- Immutable evidence that one reviewed cancelled run cannot start a GPU.
-- Its CPU-stage cleanup and original budget reservation remain unchanged.
CREATE TABLE training_cancelled_stage_admissions (
  owner_id TEXT NOT NULL,
  run_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL,
  observed_at INTEGER NOT NULL,
  recorded_at INTEGER NOT NULL,
  attestation_json TEXT NOT NULL CHECK (json_valid(attestation_json) AND length(attestation_json) <= 4096),
  PRIMARY KEY (owner_id, run_id, fingerprint)
);
