-- Bounded, owner-scoped checkpoint cache metadata. This migration does not
-- enable page fetching or change existing runs. R2 object bytes remain private.
CREATE TABLE cache_reservations (
  binding TEXT PRIMARY KEY CHECK (length(binding) = 64),
  owner_id TEXT NOT NULL,
  run_id TEXT NOT NULL REFERENCES training_plans(id),
  fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
  artifact_sha256 TEXT NOT NULL CHECK (length(artifact_sha256) = 64),
  reserved_bytes INTEGER NOT NULL CHECK (reserved_bytes BETWEEN 1 AND 1073741824),
  created_at INTEGER NOT NULL CHECK (created_at >= 0),
  expires_at INTEGER NOT NULL CHECK (expires_at > created_at),
  state TEXT NOT NULL CHECK (state IN ('active', 'deleting')),
  generation TEXT NOT NULL CHECK (length(generation) = 32)
);
CREATE INDEX cache_reservations_owner_run ON cache_reservations(owner_id, run_id);

-- A writing claim intentionally survives an ambiguous R2 write. Never delete
-- a reservation until every such claim has been reconciled.
CREATE TABLE cache_page_writers (
  binding TEXT NOT NULL REFERENCES cache_reservations(binding),
  generation TEXT NOT NULL CHECK (length(generation) = 32),
  page INTEGER NOT NULL CHECK (page BETWEEN 0 AND 1199),
  writer_id TEXT NOT NULL CHECK (length(writer_id) = 32),
  state TEXT NOT NULL CHECK (state IN ('writing', 'written')),
  PRIMARY KEY (binding, generation, page)
);

-- Counts are conservative ceilings, not a monetary provider budget.
CREATE TABLE cache_verification_budget (
  scope TEXT PRIMARY KEY CHECK (scope IN ('workspace', 'provider_fetch')),
  window_started_at INTEGER NOT NULL CHECK (window_started_at >= 0),
  used_pages INTEGER NOT NULL CHECK (used_pages >= 0)
);
