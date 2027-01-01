-- A lost provider response must not cause a second paid submission.
CREATE TABLE owner_runpod_submissions (
  plan_id TEXT PRIMARY KEY REFERENCES owner_runpod_execution_claims(plan_id),
  owner_id TEXT NOT NULL,
  plan_fingerprint TEXT NOT NULL CHECK (length(plan_fingerprint)=64),
  worker_fingerprint TEXT NOT NULL CHECK (length(worker_fingerprint)=64),
  endpoint_id TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('sending','accepted')),
  provider_job_id TEXT,
  created_at INTEGER NOT NULL,
  CHECK ((state='sending' AND provider_job_id IS NULL) OR
         (state='accepted' AND provider_job_id IS NOT NULL))
);
