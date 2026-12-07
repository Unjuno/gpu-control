CREATE TABLE experiment_run_context (
  owner_id TEXT NOT NULL,
  run_id TEXT NOT NULL CHECK (length(run_id) = 32 AND run_id NOT GLOB '*[^0-9a-f]*'),
  label TEXT NOT NULL CHECK (length(label) BETWEEN 1 AND 80),
  created_at INTEGER NOT NULL,
  PRIMARY KEY (owner_id, run_id)
);

CREATE INDEX idx_experiment_run_context_owner_recent
  ON experiment_run_context(owner_id, created_at DESC, run_id DESC);
