-- A durable one-shot CPU input-description claim. A missing response never
-- authorizes a second Sandbox. The stopped source receipt remains separate.
CREATE TABLE owner_runpod_input_descriptions (
  plan_id TEXT PRIMARY KEY REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
  source_sandbox_id TEXT NOT NULL,
  stage_binding_json TEXT NOT NULL CHECK (json_valid(stage_binding_json)),
  state TEXT NOT NULL CHECK (state IN ('claimed','described')),
  metadata_json TEXT CHECK (metadata_json IS NULL OR json_valid(metadata_json)),
  sandbox_id TEXT,
  claimed_at INTEGER NOT NULL CHECK (claimed_at >= 0),
  described_at INTEGER,
  CHECK ((state='claimed' AND metadata_json IS NULL AND sandbox_id IS NULL AND described_at IS NULL) OR
         (state='described' AND metadata_json IS NOT NULL AND sandbox_id IS NOT NULL AND described_at>=claimed_at))
);
