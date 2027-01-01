-- Encrypted per-run callback credentials; plaintext is never stored in D1.
CREATE TABLE owner_runpod_claim_credentials (
  plan_id TEXT PRIMARY KEY REFERENCES owner_runpod_execution_claims(plan_id),
  owner_id TEXT NOT NULL,
  plan_fingerprint TEXT NOT NULL CHECK (length(plan_fingerprint)=64),
  key_id TEXT NOT NULL UNIQUE CHECK (length(key_id)=32),
  iv_b64 TEXT NOT NULL,
  ciphertext_b64 TEXT NOT NULL,
  expires_at INTEGER NOT NULL
);
