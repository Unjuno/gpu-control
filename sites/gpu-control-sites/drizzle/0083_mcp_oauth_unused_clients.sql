-- Legacy registrations have no authorization history marker. Keep them.
-- New anonymous registrations expire unless an owner completes consent.
ALTER TABLE mcp_oauth_clients ADD COLUMN unused_expires_at INTEGER
  CHECK (unused_expires_at IS NULL OR unused_expires_at > created_at);
CREATE INDEX mcp_oauth_clients_unused_expiry ON mcp_oauth_clients(unused_expires_at);
CREATE INDEX mcp_oauth_pending_by_client ON mcp_oauth_authorization_requests(client_id, expires_at);
CREATE INDEX mcp_oauth_codes_by_client ON mcp_oauth_authorization_codes(client_id, expires_at);
CREATE INDEX mcp_oauth_tokens_by_client ON mcp_oauth_tokens(client_id, expires_at);

-- Only an owner-authorized code issuance promotes an anonymous registration.
-- Starting the public consent flow cannot extend the lifetime of the client.
CREATE TRIGGER mcp_oauth_retain_authorized_client
AFTER INSERT ON mcp_oauth_authorization_codes
BEGIN
  UPDATE mcp_oauth_clients SET unused_expires_at=NULL
    WHERE client_id=NEW.client_id AND unused_expires_at IS NOT NULL;
END;

PRAGMA foreign_key_check;
