-- A single multipart operation belongs to one immutable owner/run/input.
-- Creating and completing operations are fenced before contacting R2, so a
-- lost response never starts a second upload or marks an object ready.
CREATE TABLE owner_runpod_multipart_uploads (
  plan_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('source','wheelhouse')),
  owner_id TEXT NOT NULL,
  plan_fingerprint TEXT NOT NULL CHECK (length(plan_fingerprint)=64),
  worker_fingerprint TEXT NOT NULL CHECK (length(worker_fingerprint)=64),
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 1 AND 2148532224),
  part_size INTEGER NOT NULL CHECK (part_size=8388608),
  part_count INTEGER NOT NULL CHECK (part_count BETWEEN 1 AND 257),
  upload_id TEXT,
  state TEXT NOT NULL CHECK (state IN ('creating','uploading','completing','ready')),
  created_at INTEGER NOT NULL,
  PRIMARY KEY(plan_id,kind),
  FOREIGN KEY(plan_id,kind) REFERENCES owner_runpod_inputs(plan_id,kind)
);
CREATE TABLE owner_runpod_multipart_parts (
  plan_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  part_number INTEGER NOT NULL CHECK (part_number BETWEEN 1 AND 257),
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 1 AND 8388608),
  etag TEXT,
  state TEXT NOT NULL CHECK (state IN ('uploading','ready')),
  PRIMARY KEY(plan_id,kind,part_number),
  FOREIGN KEY(plan_id,kind) REFERENCES owner_runpod_multipart_uploads(plan_id,kind)
);
