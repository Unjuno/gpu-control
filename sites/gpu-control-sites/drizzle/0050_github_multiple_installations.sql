-- A Sites owner may install the read-only GitHub App on their personal
-- account and on multiple organizations. The linked GitHub user OAuth
-- credential belongs to the owner identity, not to any one installation.
ALTER TABLE github_owner_identities
  ADD COLUMN access_token_ciphertext TEXT NOT NULL DEFAULT ''
  CHECK (length(access_token_ciphertext) <= 8192);
ALTER TABLE github_owner_identities
  ADD COLUMN access_token_iv TEXT NOT NULL DEFAULT ''
  CHECK (length(access_token_iv) <= 64);
ALTER TABLE github_owner_identities
  ADD COLUMN refresh_token_ciphertext TEXT NOT NULL DEFAULT ''
  CHECK (length(refresh_token_ciphertext) <= 8192);
ALTER TABLE github_owner_identities
  ADD COLUMN refresh_token_iv TEXT NOT NULL DEFAULT ''
  CHECK (length(refresh_token_iv) <= 64);
ALTER TABLE github_owner_identities
  ADD COLUMN access_token_expires_at INTEGER NOT NULL DEFAULT 0;
ALTER TABLE github_owner_identities
  ADD COLUMN refresh_token_expires_at INTEGER NOT NULL DEFAULT 0;

UPDATE github_owner_identities SET
  access_token_ciphertext=(SELECT access_token_ciphertext FROM github_app_installations
    WHERE github_app_installations.owner_id=github_owner_identities.owner_id LIMIT 1),
  access_token_iv=(SELECT access_token_iv FROM github_app_installations
    WHERE github_app_installations.owner_id=github_owner_identities.owner_id LIMIT 1),
  refresh_token_ciphertext=(SELECT refresh_token_ciphertext FROM github_app_installations
    WHERE github_app_installations.owner_id=github_owner_identities.owner_id LIMIT 1),
  refresh_token_iv=(SELECT refresh_token_iv FROM github_app_installations
    WHERE github_app_installations.owner_id=github_owner_identities.owner_id LIMIT 1),
  access_token_expires_at=(SELECT access_token_expires_at FROM github_app_installations
    WHERE github_app_installations.owner_id=github_owner_identities.owner_id LIMIT 1),
  refresh_token_expires_at=(SELECT refresh_token_expires_at FROM github_app_installations
    WHERE github_app_installations.owner_id=github_owner_identities.owner_id LIMIT 1)
WHERE EXISTS (SELECT 1 FROM github_app_installations
  WHERE github_app_installations.owner_id=github_owner_identities.owner_id);

CREATE TABLE github_app_installations_replacement (
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL UNIQUE,
  account_login TEXT NOT NULL,
  repository_selection TEXT NOT NULL CHECK (repository_selection IN ('selected', 'all')),
  connected_at INTEGER NOT NULL,
  user_authorized_repositories_json TEXT NOT NULL DEFAULT '[]'
    CHECK (length(user_authorized_repositories_json) <= 131072),
  PRIMARY KEY (owner_id, installation_id)
);

INSERT INTO github_app_installations_replacement (
  owner_id, installation_id, account_login, repository_selection,
  connected_at, user_authorized_repositories_json
)
SELECT owner_id, installation_id, account_login, repository_selection,
  connected_at, user_authorized_repositories_json
FROM github_app_installations;

DROP TABLE github_app_installations;
ALTER TABLE github_app_installations_replacement RENAME TO github_app_installations;
CREATE INDEX github_app_installations_owner ON github_app_installations(owner_id, connected_at);

PRAGMA foreign_key_check;
