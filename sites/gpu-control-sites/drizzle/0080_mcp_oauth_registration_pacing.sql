-- One shared, continuously replenished registration allowance. Historical
-- per-source counters and registered clients remain intact.
CREATE TABLE mcp_oauth_registration_pacing (
  scope TEXT PRIMARY KEY CHECK(scope='workspace'),
  next_at INTEGER NOT NULL CHECK(next_at >= 0)
);

-- Preserve recent pressure during upgrade, with at most eight minutes until
-- one new slot opens. Never invalidate an existing client or refresh token.
INSERT INTO mcp_oauth_registration_pacing(scope,next_at)
SELECT 'workspace', CASE WHEN count(*)=0 THEN 0
  ELSE unixepoch()+480*min(20,count(*)) END FROM mcp_oauth_clients
WHERE created_at > unixepoch()-9600;
