-- Append-only observations for the reviewed legacy MAP cleanup reconciliation.
CREATE TABLE legacy_map_cleanup_evidence (
  owner_id TEXT NOT NULL,
  run_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL,
  observed_at INTEGER NOT NULL,
  evidence_json TEXT NOT NULL CHECK (json_valid(evidence_json) AND length(evidence_json) <= 4096),
  PRIMARY KEY (owner_id, run_id, fingerprint, observed_at)
);
