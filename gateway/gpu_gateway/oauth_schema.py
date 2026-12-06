"""SQLAlchemy schema for the Gateway's local OAuth and owner login state."""
from __future__ import annotations

from sqlalchemy import BigInteger, JSON, Boolean, Column, Integer, MetaData, String, Table, Text

oauth_metadata = MetaData()

oauth_admin = Table(
    "gateway_oauth_admin_v1", oauth_metadata,
    Column("id", Integer, primary_key=True),
    Column("salt_hex", String(64), nullable=False),
    Column("password_hash_hex", String(128), nullable=False),
    Column("created_at", Integer, nullable=False),
)
oauth_login_guard = Table(
    "gateway_oauth_login_guard_v1", oauth_metadata,
    Column("id", Integer, primary_key=True),
    Column("failures", Integer, nullable=False),
    Column("window_started", Integer, nullable=False),
    Column("locked_until", Integer, nullable=False),
)
oauth_login_source_buckets = Table(
    "gateway_oauth_login_source_buckets_v1", oauth_metadata,
    Column("source_hash", String(64), primary_key=True),
    Column("attempts", Integer, nullable=False),
    Column("window_started", Integer, nullable=False),
    Column("expires_at", Integer, nullable=False),
)
oauth_login_budget = Table(
    "gateway_oauth_login_budget_v1", oauth_metadata,
    Column("id", Integer, primary_key=True),
    Column("tokens_micro", Integer, nullable=False),
    Column("updated_at_us", BigInteger, nullable=False),
)

oauth_bootstrap = Table(
    "gateway_oauth_bootstrap_v1", oauth_metadata,
    Column("id", Integer, primary_key=True),
    Column("token_hash", String(64), nullable=False),
    Column("expires_at", Integer, nullable=False),
)
oauth_sessions = Table(
    "gateway_oauth_sessions_v1", oauth_metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("csrf", String(96), nullable=False),
    Column("expires_at", Integer, nullable=False),
    Column("created_at", Integer, nullable=False),
)
oauth_clients = Table(
    "gateway_oauth_clients_v1", oauth_metadata,
    Column("client_id", String(128), primary_key=True),
    Column("redirect_uris", JSON, nullable=False),
    Column("client_name", String(160), nullable=False),
    Column("created_at", Integer, nullable=False),
    Column("expires_at", Integer, nullable=False),
    Column("persistent", Boolean, nullable=False, default=False, server_default="false"),
)
oauth_codes = Table(
    "gateway_oauth_codes_v1", oauth_metadata,
    Column("code_hash", String(64), primary_key=True),
    Column("client_id", String(128), nullable=False),
    Column("redirect_uri", Text, nullable=False),
    Column("scope", Text, nullable=False),
    Column("resource", Text, nullable=False),
    Column("code_challenge", String(128), nullable=False),
    Column("subject", String(64), nullable=False),
    Column("expires_at", Integer, nullable=False),
    Column("created_at", Integer, nullable=False),
)
oauth_tokens = Table(
    "gateway_oauth_tokens_v1", oauth_metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("kind", String(16), nullable=False),
    Column("client_id", String(128), nullable=False),
    Column("subject", String(64), nullable=False),
    Column("scope", Text, nullable=False),
    Column("resource", Text, nullable=False),
    Column("expires_at", Integer, nullable=False),
    Column("created_at", Integer, nullable=False),
    Column("revoked", Boolean, nullable=False, default=False),
    Column("grant_id", String(64), nullable=True),
)
