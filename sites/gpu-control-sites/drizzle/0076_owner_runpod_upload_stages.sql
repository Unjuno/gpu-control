-- A binding/upload claim is one-shot even when the adapter response is lost.
-- The per-run key is encrypted separately in owner_runpod_claim_credentials.
CREATE TABLE owner_runpod_upload_stages (
  plan_id TEXT PRIMARY KEY REFERENCES training_plans(id),
  owner_id TEXT NOT NULL,
  fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
  state TEXT NOT NULL CHECK (state IN ('binding','bound','uploaded')),
  worker_plan_json TEXT CHECK (worker_plan_json IS NULL OR json_valid(worker_plan_json)),
  worker_fingerprint TEXT,
  sandbox_id TEXT,
  claimed_at INTEGER NOT NULL CHECK (claimed_at >= 0),
  uploaded_at INTEGER,
  CHECK ((state='binding' AND worker_plan_json IS NULL AND worker_fingerprint IS NULL AND sandbox_id IS NULL AND uploaded_at IS NULL) OR
         (state='bound' AND worker_plan_json IS NOT NULL AND length(worker_fingerprint)=64 AND sandbox_id IS NULL AND uploaded_at IS NULL) OR
         (state='uploaded' AND worker_plan_json IS NOT NULL AND length(worker_fingerprint)=64 AND sandbox_id IS NOT NULL AND uploaded_at>=claimed_at))
);
