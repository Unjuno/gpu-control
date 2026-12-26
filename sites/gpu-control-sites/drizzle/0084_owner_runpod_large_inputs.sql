-- Larger wheel inputs have separate ledgers. A new plan may use these
-- only when its approved funding attests the exact compatible image.
-- No changes to prior claims, uploads, cleanup receipts, or byte limits.
CREATE TABLE owner_runpod_inputs_v2 (
  plan_id TEXT NOT NULL REFERENCES owner_runpod_execution_claims(plan_id),
  owner_id TEXT NOT NULL,
  plan_fingerprint TEXT NOT NULL CHECK (length(plan_fingerprint)=64),
  worker_fingerprint TEXT NOT NULL CHECK (length(worker_fingerprint)=64),
  kind TEXT NOT NULL CHECK (kind IN ('source','wheelhouse')),
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 1 AND CASE kind WHEN 'source' THEN 71303168 ELSE 4296015872 END),
  state TEXT NOT NULL CHECK (state IN ('uploading','ready')),
  created_at INTEGER NOT NULL,
  PRIMARY KEY(plan_id,kind)
);
CREATE TABLE owner_runpod_input_cleanup_v2 (
  plan_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('source','wheelhouse')),
  owner_id TEXT NOT NULL,
  plan_fingerprint TEXT NOT NULL CHECK (length(plan_fingerprint)=64),
  worker_fingerprint TEXT NOT NULL CHECK (length(worker_fingerprint)=64),
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  state TEXT NOT NULL CHECK (state IN ('deleting','confirmed')),
  observed_at INTEGER NOT NULL,
  PRIMARY KEY(plan_id,kind),
  FOREIGN KEY(plan_id,kind) REFERENCES owner_runpod_inputs_v2(plan_id,kind)
);
CREATE TABLE owner_runpod_multipart_uploads_v2 (
  plan_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('source','wheelhouse')),
  owner_id TEXT NOT NULL,
  plan_fingerprint TEXT NOT NULL CHECK (length(plan_fingerprint)=64),
  worker_fingerprint TEXT NOT NULL CHECK (length(worker_fingerprint)=64),
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 1 AND CASE kind WHEN 'source' THEN 71303168 ELSE 4296015872 END),
  part_size INTEGER NOT NULL CHECK (part_size=8388608),
  part_count INTEGER NOT NULL CHECK (part_count BETWEEN 1 AND 513),
  upload_id TEXT,
  state TEXT NOT NULL CHECK (state IN ('creating','uploading','completing','ready')),
  created_at INTEGER NOT NULL,
  CHECK (part_count = (size_bytes + part_size - 1) / part_size),
  PRIMARY KEY(plan_id,kind),
  FOREIGN KEY(plan_id,kind) REFERENCES owner_runpod_inputs_v2(plan_id,kind)
);
CREATE TABLE owner_runpod_multipart_parts_v2 (
  plan_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  part_number INTEGER NOT NULL CHECK (part_number BETWEEN 1 AND 513),
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 1 AND 8388608),
  etag TEXT,
  state TEXT NOT NULL CHECK (state IN ('uploading','ready')),
  PRIMARY KEY(plan_id,kind,part_number),
  FOREIGN KEY(plan_id,kind) REFERENCES owner_runpod_multipart_uploads_v2(plan_id,kind)
);

-- Both generations share a single execution claim. Refuse a second input
-- namespace even if an old handler is still serving a request during rollout.
CREATE TRIGGER owner_runpod_inputs_v2_plan
BEFORE INSERT ON owner_runpod_inputs_v2
WHEN EXISTS (SELECT 1 FROM owner_runpod_inputs WHERE plan_id=NEW.plan_id)
  OR NOT EXISTS (
    SELECT 1 FROM training_plans p JOIN owner_runpod_execution_claims c
      ON c.plan_id=p.id AND c.owner_id=p.owner_id AND c.plan_fingerprint=p.fingerprint
    WHERE p.id=NEW.plan_id AND p.owner_id=NEW.owner_id AND p.fingerprint=NEW.plan_fingerprint
      AND c.worker_fingerprint=NEW.worker_fingerprint AND c.claimed_at IS NULL
      AND json_valid(p.plan_json)
      AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
      AND json_type(p.plan_json,'$.release_bound')='true'
      AND json_type(p.plan_json,'$.provider_charge_hard_capped')='true'
      AND json_extract(p.plan_json,'$.funding.wheelhouse_limit_bytes')=4294967296
      AND json_extract(p.plan_json,'$.funding.large_input_worker_digest')=json_extract(p.plan_json,'$.image_digest')
  )
BEGIN
  SELECT RAISE(ABORT,'RUNPOD_INPUT_PROFILE_MISMATCH');
END;
CREATE TRIGGER owner_runpod_inputs_legacy_plan
BEFORE INSERT ON owner_runpod_inputs
WHEN EXISTS (SELECT 1 FROM owner_runpod_inputs_v2 WHERE plan_id=NEW.plan_id)
  OR EXISTS (SELECT 1 FROM training_plans p WHERE p.id=NEW.plan_id AND json_valid(p.plan_json)
             AND json_extract(p.plan_json,'$.funding.wheelhouse_limit_bytes')=4294967296)
BEGIN
  SELECT RAISE(ABORT,'RUNPOD_INPUT_PROFILE_MISMATCH');
END;
