-- Public OAuth requests are short-lived consent state, not a consumable daily
-- allowance. Bound only outstanding requests so abandoned traffic cannot
-- exhaust a legitimate owner's quota for the rest of a UTC day.
ALTER TABLE mcp_oauth_authorization_requests
  ADD COLUMN requester_ip_hash TEXT NOT NULL
  DEFAULT '0000000000000000000000000000000000000000000000000000000000000000'
  CHECK (length(requester_ip_hash) = 64);

CREATE INDEX mcp_oauth_authorization_requests_pending_ip
  ON mcp_oauth_authorization_requests(requester_ip_hash, consumed_at, expires_at);

DROP TABLE mcp_oauth_authorization_cleanup_days;
DROP TABLE mcp_oauth_authorization_reservations;
DROP TABLE mcp_oauth_authorization_limits;

CREATE TRIGGER mcp_oauth_authorization_requests_enforce_pending_caps
BEFORE INSERT ON mcp_oauth_authorization_requests
WHEN
  (SELECT COUNT(*) FROM mcp_oauth_authorization_requests
    WHERE requester_ip_hash=NEW.requester_ip_hash
      AND consumed_at IS NULL AND expires_at>NEW.created_at) >= 20
  OR
  (SELECT COUNT(*) FROM mcp_oauth_authorization_requests
    WHERE client_id=NEW.client_id
      AND consumed_at IS NULL AND expires_at>NEW.created_at) >= 50
  OR
  (SELECT COUNT(*) FROM mcp_oauth_authorization_requests
    WHERE consumed_at IS NULL AND expires_at>NEW.created_at) >= 200
BEGIN
  SELECT RAISE(ABORT, 'MCP_OAUTH_AUTHORIZATION_RATE_LIMITED');
END;

PRAGMA foreign_key_check;
