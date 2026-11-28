-- Keep each accepted authorization slot as an individually reversible row.
-- The legacy counter table remains as a baseline so an upgrade on the same
-- UTC day preserves quota already consumed before this migration.
CREATE TABLE mcp_oauth_authorization_reservations (
  reservation_id TEXT NOT NULL CHECK (length(reservation_id) = 32),
  limiter_hash TEXT NOT NULL CHECK (length(limiter_hash) = 64),
  period_day TEXT NOT NULL CHECK (length(period_day) = 10),
  limit_count INTEGER NOT NULL CHECK (limit_count BETWEEN 1 AND 200),
  PRIMARY KEY (reservation_id, limiter_hash)
);

CREATE INDEX mcp_oauth_authorization_reservations_bucket
  ON mcp_oauth_authorization_reservations(limiter_hash, period_day);

CREATE TRIGGER mcp_oauth_authorization_reservations_enforce_limit
BEFORE INSERT ON mcp_oauth_authorization_reservations
WHEN COALESCE((SELECT authorization_count FROM mcp_oauth_authorization_limits
  WHERE limiter_hash=NEW.limiter_hash AND period_day=NEW.period_day), 0) +
  (SELECT COUNT(*) FROM mcp_oauth_authorization_reservations
    WHERE limiter_hash=NEW.limiter_hash AND period_day=NEW.period_day) >= NEW.limit_count
BEGIN
  SELECT RAISE(ABORT, 'MCP_OAUTH_AUTHORIZATION_RATE_LIMITED');
END;

CREATE TABLE mcp_oauth_authorization_cleanup_days (
  period_day TEXT PRIMARY KEY CHECK (length(period_day) = 10)
);

PRAGMA foreign_key_check;
