-- Never expire ambiguous evaluation attempts. A lost reply permits result reads only.
CREATE TABLE owner_hf_execution_claims (
  plan_id TEXT PRIMARY KEY NOT NULL REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64),
  space_revision TEXT NOT NULL CHECK(length(space_revision)=40),
  claimed_at INTEGER NOT NULL CHECK(claimed_at>0)
);
