-- Preserve current owner bindings while allowing an explicitly all-repository
-- read-only GitHub App installation. Per-source reads remain narrowed to one
-- repository-scoped installation token and the linked user's current access.
CREATE TABLE github_app_installations_replacement (
  owner_id TEXT PRIMARY KEY,
  installation_id TEXT NOT NULL UNIQUE,
  account_login TEXT NOT NULL,
  repository_selection TEXT NOT NULL CHECK (repository_selection IN ('selected', 'all')),
  connected_at INTEGER NOT NULL,
  user_authorized_repositories_json TEXT NOT NULL DEFAULT '[]'
    CHECK (length(user_authorized_repositories_json) <= 131072),
  access_token_ciphertext TEXT NOT NULL DEFAULT ''
    CHECK (length(access_token_ciphertext) <= 8192),
  access_token_iv TEXT NOT NULL DEFAULT ''
    CHECK (length(access_token_iv) <= 64),
  refresh_token_ciphertext TEXT NOT NULL DEFAULT ''
    CHECK (length(refresh_token_ciphertext) <= 8192),
  refresh_token_iv TEXT NOT NULL DEFAULT ''
    CHECK (length(refresh_token_iv) <= 64),
  access_token_expires_at INTEGER NOT NULL DEFAULT 0,
  refresh_token_expires_at INTEGER NOT NULL DEFAULT 0
);

INSERT INTO github_app_installations_replacement (
  owner_id, installation_id, account_login, repository_selection, connected_at,
  user_authorized_repositories_json, access_token_ciphertext, access_token_iv,
  refresh_token_ciphertext, refresh_token_iv, access_token_expires_at,
  refresh_token_expires_at
)
SELECT
  owner_id, installation_id, account_login, repository_selection, connected_at,
  user_authorized_repositories_json, access_token_ciphertext, access_token_iv,
  refresh_token_ciphertext, refresh_token_iv, access_token_expires_at,
  refresh_token_expires_at
FROM github_app_installations;

DROP TABLE github_app_installations;
ALTER TABLE github_app_installations_replacement RENAME TO github_app_installations;

PRAGMA foreign_key_check;
