ALTER TABLE github_app_installations
  ADD COLUMN authorization_mode TEXT NOT NULL DEFAULT 'user_oauth'
  CHECK (authorization_mode IN ('user_oauth', 'app_installation'));

PRAGMA foreign_key_check;
