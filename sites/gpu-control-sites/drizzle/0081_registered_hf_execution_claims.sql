-- The fixed Orbitune Space must spend a dispatched approval before entering
-- ZeroGPU. A cold start or loss of the Space's journal cannot spend it again.
CREATE TABLE registered_hf_execution_claims (
  run_id TEXT PRIMARY KEY REFERENCES gateway_delegated_plans(id),
  plan_fingerprint TEXT NOT NULL CHECK(length(plan_fingerprint)=64),
  claimed_at INTEGER NOT NULL CHECK(claimed_at>=0)
);
