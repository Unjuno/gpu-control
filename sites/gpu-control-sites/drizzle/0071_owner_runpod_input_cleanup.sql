-- Durable deletion observations for private staged inputs. An uncertain
-- attempt stays deleting until the same bound object is reconciled.
CREATE TABLE owner_runpod_input_cleanup (
  plan_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('source','wheelhouse')),
  owner_id TEXT NOT NULL,
  plan_fingerprint TEXT NOT NULL CHECK (length(plan_fingerprint)=64),
  worker_fingerprint TEXT NOT NULL CHECK (length(worker_fingerprint)=64),
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  state TEXT NOT NULL CHECK (state IN ('deleting','confirmed')),
  observed_at INTEGER NOT NULL,
  PRIMARY KEY(plan_id,kind),
  FOREIGN KEY(plan_id,kind) REFERENCES owner_runpod_inputs(plan_id,kind)
);
