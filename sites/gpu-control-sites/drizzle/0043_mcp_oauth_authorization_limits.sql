CREATE TABLE mcp_oauth_authorization_limits (
  limiter_hash TEXT NOT NULL CHECK (length(limiter_hash) = 64),
  period_day TEXT NOT NULL CHECK (length(period_day) = 10),
  authorization_count INTEGER NOT NULL CHECK (authorization_count BETWEEN 1 AND 200),
  PRIMARY KEY (limiter_hash, period_day)
);

CREATE INDEX mcp_oauth_authorization_limits_period
  ON mcp_oauth_authorization_limits(period_day);

PRAGMA foreign_key_check;
