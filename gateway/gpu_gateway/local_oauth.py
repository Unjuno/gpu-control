from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy import (BigInteger, JSON, Boolean, Column, Integer, String, Table,
                        Text, delete, func, insert, or_, select, update)

from .service import GatewayError
from .store import metadata

LOCAL_SCOPES = ("experiments:read", "experiments:run", "experiments:cancel", "offline_access")

oauth_admin = Table(
    "gateway_oauth_admin_v1", metadata,
    Column("id", Integer, primary_key=True),
    Column("salt_hex", String(64), nullable=False),
    Column("password_hash_hex", String(128), nullable=False),
    Column("created_at", Integer, nullable=False),
)
oauth_login_guard = Table(
    "gateway_oauth_login_guard_v1", metadata,
    Column("id", Integer, primary_key=True),
    Column("failures", Integer, nullable=False),
    Column("window_started", Integer, nullable=False),
    Column("locked_until", Integer, nullable=False),
)
oauth_login_source_buckets = Table(
    "gateway_oauth_login_source_buckets_v1", metadata,
    Column("source_hash", String(64), primary_key=True),
    Column("attempts", Integer, nullable=False),
    Column("window_started", Integer, nullable=False),
    Column("expires_at", Integer, nullable=False),
)
oauth_login_budget = Table(
    "gateway_oauth_login_budget_v1", metadata,
    Column("id", Integer, primary_key=True),
    Column("tokens_micro", Integer, nullable=False),
    Column("updated_at_us", BigInteger, nullable=False),
)
LOGIN_SOURCE_ATTEMPTS = 5
LOGIN_SOURCE_WINDOW_SECONDS = 300
LOGIN_SOURCE_BUCKET_LIMIT = 1024
LOGIN_GLOBAL_BURST = 4
LOGIN_TOKEN_SCALE = 1_000_000
LOGIN_GLOBAL_REFILL_MICRO_PER_SECOND = LOGIN_TOKEN_SCALE
# Provisional dynamic clients expire; persistent owner-approved clients do not
# count toward this capacity. The control row serializes the cap across workers.
OAUTH_PROVISIONAL_CLIENT_LIMIT = 256
# Registration has its own budget. It cannot starve password sign-in.
# At most 32 + 3600 / 20 anonymous allocations can coexist in a fresh
# one-hour window. Leave headroom for earlier clients during upgrades.
REGISTRATION_BURST = 32
REGISTRATION_REFILL_SECONDS = 20
REGISTRATION_SOURCE_BURST = 6
REGISTRATION_SOURCE_REFILL_SECONDS = 300
oauth_registration_buckets = Table(
    "gateway_oauth_registration_buckets_v1", metadata,
    Column("bucket", String(64), primary_key=True),
    Column("next_free_at", BigInteger, nullable=False),
)


def _reserve_registration(c, source, now):
    """Consume both buckets under the control lock or roll back both."""
    if not isinstance(source, str) or not re.fullmatch(r'[a-f0-9]{64}', source):
        raise GatewayError("temporarily_unavailable", "Registration source unavailable", 503)
    table = oauth_registration_buckets
    # Fully refilled buckets hold no remaining debt or identifying data.
    c.execute(delete(table).where(table.c.next_free_at <= now))
    for key, burst, interval in (
        (source, REGISTRATION_SOURCE_BURST, REGISTRATION_SOURCE_REFILL_SECONDS),
        ("global", REGISTRATION_BURST, REGISTRATION_REFILL_SECONDS),
    ):
        tail = c.execute(select(table.c.next_free_at).where(table.c.bucket == key)).scalar_one_or_none()
        next_free = max(now, tail or now) + interval
        retry = next_free - now - burst * interval
        if retry > 0:
            raise GatewayError("temporarily_unavailable", "Registration rate limit reached", 429,
                               headers={"Retry-After": str(retry)})
        if tail is None:
            c.execute(insert(table).values(bucket=key, next_free_at=next_free))
        else:
            c.execute(update(table).where(table.c.bucket == key).values(next_free_at=next_free))


oauth_bootstrap = Table(
    "gateway_oauth_bootstrap_v1", metadata,
    Column("id", Integer, primary_key=True),
    Column("token_hash", String(64), nullable=False),
    Column("expires_at", Integer, nullable=False),
)
oauth_sessions = Table(
    "gateway_oauth_sessions_v1", metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("csrf", String(96), nullable=False),
    Column("expires_at", Integer, nullable=False),
    Column("created_at", Integer, nullable=False),
)
oauth_clients = Table(
    "gateway_oauth_clients_v1", metadata,
    Column("client_id", String(128), primary_key=True),
    Column("redirect_uris", JSON, nullable=False),
    Column("client_name", String(160), nullable=False),
    Column("created_at", Integer, nullable=False),
    Column("expires_at", Integer, nullable=False),
    Column("persistent", Boolean, nullable=False, default=False, server_default="false"),
)
oauth_codes = Table(
    "gateway_oauth_codes_v1", metadata,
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
    "gateway_oauth_tokens_v1", metadata,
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


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _password_digest(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


def _valid_next(value: str) -> bool:
    return isinstance(value, str) and value.startswith("/") and not value.startswith("//") and "\x00" not in value


@dataclass(frozen=True)
class LocalSession:
    token: str
    csrf: str
    expires_at: int


class LocalOAuth:
    """Small single-owner OAuth 2.1 authorization server for the gateway.

    It is intentionally narrow: one human owner, public PKCE clients, opaque
    access/refresh tokens, DCR, and exact resource binding. GPU provider secrets
    are unrelated to this token store.
    """

    def __init__(self, settings, store):
        self.settings = settings
        self.store = store
        self._login_kdf_slots = threading.BoundedSemaphore(2)

    def try_acquire_login_slot(self) -> bool:
        return self._login_kdf_slots.acquire(blocking=False)

    def release_login_slot(self) -> None:
        self._login_kdf_slots.release()

    @property
    def issuer(self) -> str:
        return self.settings.public_url.rstrip("/")

    @property
    def resource(self) -> str:
        return self.settings.resource

    def configured(self) -> bool:
        with self.store.engine.connect() as c:
            return c.execute(select(oauth_admin.c.id).where(oauth_admin.c.id == 1)).first() is not None

    def seed_bootstrap(self, token: str, *, ttl_seconds: int = 3600) -> None:
        if not token or ttl_seconds < 60 or ttl_seconds > 86400:
            raise ValueError("invalid bootstrap token or TTL")
        now = int(time.time())
        with self.store.transaction() as c:
            c.execute(delete(oauth_bootstrap))
            c.execute(insert(oauth_bootstrap).values(id=1, token_hash=_sha(token), expires_at=now + ttl_seconds))

    def bootstrap_admin(self, token: str, password: str) -> None:
        if not isinstance(password, str) or not 12 <= len(password) <= 256:
            raise GatewayError("weak_password", "Password must be 12-256 characters", 400)
        now = int(time.time())
        with self.store.transaction() as c:
            existing = c.execute(select(oauth_admin.c.id).where(oauth_admin.c.id == 1)).first()
            if existing is not None:
                raise GatewayError("already_configured", "Owner authentication is already configured", 409)
            row = c.execute(select(oauth_bootstrap).where(oauth_bootstrap.c.id == 1).with_for_update()).mappings().first()
            if row is None or row["expires_at"] <= now or not secrets.compare_digest(row["token_hash"], _sha(token)):
                raise GatewayError("invalid_setup_token", "Setup link is invalid or expired", 401)
            salt = secrets.token_bytes(16)
            digest = _password_digest(password, salt)
            c.execute(insert(oauth_admin).values(
                id=1, salt_hex=salt.hex(), password_hash_hex=digest.hex(), created_at=now
            ))
            c.execute(delete(oauth_bootstrap))

    def login(self, password: str, source_hash: str) -> LocalSession:
        if not self.try_acquire_login_slot():
            raise GatewayError("login_busy", "Sign-in is temporarily busy", 503,
                               headers={"Retry-After": "1"})
        try:
            return self._login_admitted(password, source_hash)
        finally:
            self.release_login_slot()

    def _login_admitted(self, password: str, source_hash: str) -> LocalSession:
        if not isinstance(source_hash, str) or len(source_hash) != 64 or any(
                character not in "0123456789abcdef" for character in source_hash):
            raise GatewayError("login_source_unavailable", "Sign-in is temporarily unavailable", 503)
        now = int(time.time())
        now_us = int(time.time() * 1_000_000)
        raw = "gs_" + secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        expires = now + 12 * 3600
        denial: GatewayError | None = None
        admin = None
        with self.store.transaction() as c:
            row = c.execute(select(oauth_admin).where(oauth_admin.c.id == 1)).mappings().first()
            if row is None:
                raise GatewayError("auth_not_configured", "Complete owner setup first", 503)
            budget = c.execute(select(oauth_login_budget).where(
                oauth_login_budget.c.id == 1
            ).with_for_update()).mappings().first()
            if budget is None:
                raise GatewayError("login_budget_unavailable", "Sign-in is temporarily unavailable", 503)
            c.execute(delete(oauth_login_source_buckets).where(
                oauth_login_source_buckets.c.expires_at <= now
            ))
            source = c.execute(select(oauth_login_source_buckets).where(
                oauth_login_source_buckets.c.source_hash == source_hash
            ).with_for_update()).mappings().first()
            if source is not None and source["attempts"] >= LOGIN_SOURCE_ATTEMPTS:
                denial = GatewayError(
                    "login_rate_limited", "Too many sign-in attempts from this network; try again later", 429,
                    headers={"Retry-After": str(LOGIN_SOURCE_WINDOW_SECONDS)},
                )
            elif source is None and c.execute(
                    select(func.count()).select_from(oauth_login_source_buckets)).scalar_one() >= LOGIN_SOURCE_BUCKET_LIMIT:
                denial = GatewayError("login_busy", "Sign-in is temporarily busy", 503,
                                      headers={"Retry-After": "1"})
            else:
                elapsed_us = max(0, now_us - int(budget["updated_at_us"]))
                tokens = min(
                    LOGIN_GLOBAL_BURST * LOGIN_TOKEN_SCALE,
                    int(budget["tokens_micro"]) + elapsed_us * LOGIN_GLOBAL_REFILL_MICRO_PER_SECOND // 1_000_000,
                )
                if tokens < LOGIN_TOKEN_SCALE:
                    denial = GatewayError("login_busy", "Sign-in is temporarily busy", 503,
                                          headers={"Retry-After": "1"})
                else:
                    c.execute(update(oauth_login_budget).where(
                        oauth_login_budget.c.id == 1
                    ).values(tokens_micro=tokens - LOGIN_TOKEN_SCALE,
                             updated_at_us=max(now_us, budget["updated_at_us"])))
                    if source is None:
                        c.execute(insert(oauth_login_source_buckets).values(
                            source_hash=source_hash, attempts=1, window_started=now,
                            expires_at=now + LOGIN_SOURCE_WINDOW_SECONDS,
                        ))
                    else:
                        c.execute(update(oauth_login_source_buckets).where(
                            oauth_login_source_buckets.c.source_hash == source_hash
                        ).values(attempts=source["attempts"] + 1))
                    admin = dict(row)
        if denial is not None:
            raise denial
        if admin is None:
            raise GatewayError("login_budget_unavailable", "Sign-in is temporarily unavailable", 503)
        try:
            actual = _password_digest(password, bytes.fromhex(admin["salt_hex"])).hex()
        except (ValueError, TypeError):
            actual = ""
        if not secrets.compare_digest(actual, admin["password_hash_hex"]):
            raise GatewayError("invalid_credentials", "Invalid credentials", 401)
        with self.store.transaction() as c:
            current = c.execute(select(oauth_admin).where(oauth_admin.c.id == 1)).mappings().first()
            if (current is None or current["salt_hex"] != admin["salt_hex"] or
                    current["password_hash_hex"] != admin["password_hash_hex"]):
                raise GatewayError("invalid_credentials", "Invalid credentials", 401)
            c.execute(delete(oauth_sessions).where(oauth_sessions.c.expires_at <= now))
            c.execute(insert(oauth_sessions).values(
                token_hash=_sha(raw), csrf=csrf, expires_at=expires, created_at=now
            ))
        return LocalSession(raw, csrf, expires)

    def session(self, raw: str) -> dict:
        now = int(time.time())
        if not isinstance(raw, str) or not raw:
            raise GatewayError("invalid_session", "Sign in again", 401)
        with self.store.engine.connect() as c:
            row = c.execute(select(oauth_sessions).where(
                oauth_sessions.c.token_hash == _sha(raw),
                oauth_sessions.c.expires_at > now,
            )).mappings().first()
        if row is None:
            raise GatewayError("invalid_session", "Sign in again", 401)
        return {"sub": "owner", "csrf": row["csrf"], "expires_at": row["expires_at"]}

    def logout(self, raw: str) -> None:
        if not raw:
            return
        with self.store.transaction() as c:
            c.execute(delete(oauth_sessions).where(oauth_sessions.c.token_hash == _sha(raw)))

    def _validate_redirect_uri(self, uri: str) -> str:
        try:
            p = urlsplit(uri)
        except ValueError:
            raise GatewayError("invalid_client_metadata", "Invalid redirect URI", 400)
        if p.fragment or p.username or p.password or not uri.isascii():
            raise GatewayError("invalid_client_metadata", "Invalid redirect URI", 400)
        host = (p.hostname or "").lower()
        stable_chatgpt_callback = (
            p.scheme == "https" and p.netloc == "chatgpt.com" and not p.query and
            p.path == "/connector_platform_oauth_redirect"
        )
        callback_id = p.path.removeprefix("/connector/oauth/")
        callback_id_chatgpt_callback = (
            p.scheme == "https" and p.netloc == "chatgpt.com" and not p.query and
            p.path.startswith("/connector/oauth/") and
            bool(re.fullmatch(r"[A-Za-z0-9._~+-]{1,200}", callback_id)) and
            callback_id not in {".", ".."}
        )
        local = host in {"localhost", "127.0.0.1", "::1"} and p.scheme == "http" and not self.settings.hosted
        if not (stable_chatgpt_callback or callback_id_chatgpt_callback or local):
            raise GatewayError("invalid_client_metadata", "OAuth redirect host is not allowed", 400)
        return uri

    def register_client(self, payload: dict, *, source_hash: str = "0" * 64) -> dict:
        if not isinstance(payload, dict):
            raise GatewayError("invalid_client_metadata", "Client metadata must be an object", 400)
        redirect_uris = payload.get("redirect_uris")
        if not isinstance(redirect_uris, list) or not 1 <= len(redirect_uris) <= 8:
            raise GatewayError("invalid_client_metadata", "redirect_uris are required", 400)
        redirect_uris = [self._validate_redirect_uri(x) for x in redirect_uris if isinstance(x, str)]
        if len(redirect_uris) != len(payload["redirect_uris"]):
            raise GatewayError("invalid_client_metadata", "redirect_uris must be strings", 400)
        method = payload.get("token_endpoint_auth_method", "none")
        if method != "none":
            raise GatewayError("invalid_client_metadata", "Only public PKCE clients are supported", 400)
        grants = payload.get("grant_types", ["authorization_code", "refresh_token"])
        if not isinstance(grants, list) or any(x not in {"authorization_code", "refresh_token"} for x in grants):
            raise GatewayError("invalid_client_metadata", "Unsupported grant type", 400)
        responses = payload.get("response_types", ["code"])
        if not isinstance(responses, list) or not responses or any(not isinstance(x, str) for x in responses) or set(responses) != {"code"}:
            raise GatewayError("invalid_client_metadata", "Only authorization code response type is supported", 400)
        name = payload.get("client_name", "MCP client")
        if not isinstance(name, str) or not name.strip():
            name = "MCP client"
        name = name.strip()[:160]
        canonical = json.dumps(
            {"redirect_uris": sorted(redirect_uris), "client_name": name},
            sort_keys=True, separators=(",", ":"),
        )
        client_id = "mcp_" + hashlib.sha256(canonical.encode()).hexdigest()[:48]
        now = int(time.time())
        expires_at = now + 3600
        with self.store.transaction() as c:
            # SQLite transactions already use BEGIN IMMEDIATE. PostgreSQL
            # needs a stable lock even when the client table is still empty.
            self.store.lock_control(c)
            c.execute(delete(oauth_clients).where(
                oauth_clients.c.persistent.is_(False), oauth_clients.c.expires_at <= now,
            ))
            existing = c.execute(select(oauth_clients).where(
                oauth_clients.c.client_id == client_id
            ).with_for_update()).mappings().first()
            if existing is None:
                _reserve_registration(c, source_hash, now)
                count = c.execute(select(func.count()).select_from(oauth_clients).where(
                    oauth_clients.c.persistent.is_(False))).scalar_one()
                if count >= OAUTH_PROVISIONAL_CLIENT_LIMIT:
                    raise GatewayError("temporarily_unavailable", "Client registration capacity reached", 429)
                c.execute(insert(oauth_clients).values(
                    client_id=client_id, redirect_uris=redirect_uris, client_name=name,
                    created_at=now, expires_at=expires_at, persistent=False,
                ))
            else:
                # A retry is a lookup. Only authenticated consent may promote
                # a provisional client or change its retention period.
                now = existing["created_at"]
        return {
            "client_id": client_id,
            "client_id_issued_at": now,
            "redirect_uris": redirect_uris,
            "client_name": name,
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        }

    def _client(self, client_id: str) -> dict:
        now = int(time.time())
        with self.store.engine.connect() as c:
            row = c.execute(select(oauth_clients).where(
                oauth_clients.c.client_id == client_id,
                or_(oauth_clients.c.persistent.is_(True), oauth_clients.c.expires_at > now),
            )).mappings().first()
        if row is None:
            raise GatewayError("invalid_client", "Unknown or expired OAuth client", 400)
        return dict(row)

    def _scope(self, value: str | None) -> str:
        requested = [x for x in (value or "experiments:read").split() if x]
        if not requested or any(x not in LOCAL_SCOPES for x in requested):
            raise GatewayError("invalid_scope", "Unsupported OAuth scope", 400)
        return " ".join(dict.fromkeys(requested))

    def authorization_details(self, params: dict, session_token: str) -> dict:
        client_id = params.get("client_id", "")
        redirect_uri = params.get("redirect_uri", "")
        state = params.get("state", "")
        if not isinstance(client_id, str) or not isinstance(redirect_uri, str):
            raise GatewayError("invalid_request", "OAuth client and redirect URI are required", 400)
        if params.get("response_type") != "code":
            raise GatewayError("unsupported_response_type", "Only response_type=code is supported", 400)
        client = self._client(client_id)
        if redirect_uri not in client["redirect_uris"]:
            raise GatewayError("invalid_request", "redirect_uri does not match registered client", 400)
        if params.get("code_challenge_method") != "S256":
            raise GatewayError("invalid_request", "PKCE S256 is required", 400)
        challenge = params.get("code_challenge", "")
        if not isinstance(challenge, str) or not 43 <= len(challenge) <= 128:
            raise GatewayError("invalid_request", "Valid PKCE code_challenge is required", 400)
        if params.get("resource") != self.resource:
            raise GatewayError("invalid_target", "OAuth resource must match the MCP resource", 400)
        self.session(session_token)
        scope = self._scope(params.get("scope"))
        if (not isinstance(state, str) or len(state) > 2048 or
                any(ord(char) < 0x20 or ord(char) == 0x7f for char in state)):
            raise GatewayError("invalid_request", "Invalid OAuth state", 400)
        return {"client_id": client_id, "client_name": client["client_name"],
                "redirect_uri": redirect_uri, "scope": scope, "state": state}

    def authorize(self, params: dict, session_token: str, csrf: str = "",
                  decision: str = "") -> str:
        details = self.authorization_details(params, session_token)
        expected_csrf = self.session(session_token)["csrf"]
        if not isinstance(csrf, str) or not csrf or not secrets.compare_digest(csrf, expected_csrf):
            raise GatewayError("csrf_failed", "OAuth authorization confirmation failed CSRF validation", 403)
        if decision != "approve":
            raise GatewayError("consent_required", "Explicit owner approval is required", 403)
        raw = "gc_" + secrets.token_urlsafe(32)
        now = int(time.time())
        with self.store.transaction() as c:
            c.execute(update(oauth_clients).where(
                oauth_clients.c.client_id == details["client_id"]
            ).values(expires_at=now + 30 * 86400, persistent=True))
            c.execute(insert(oauth_codes).values(
                code_hash=_sha(raw), client_id=details["client_id"], redirect_uri=details["redirect_uri"],
                scope=details["scope"], resource=self.resource,
                code_challenge=params["code_challenge"],
                subject="owner", expires_at=now + 300, created_at=now
            ))
        return raw

    def _consume_code(self, raw: str) -> dict:
        now = int(time.time())
        with self.store.transaction() as c:
            row = c.execute(select(oauth_codes).where(oauth_codes.c.code_hash == _sha(raw)).with_for_update()).mappings().first()
            if row is None:
                raise GatewayError("invalid_grant", "Authorization code is invalid", 400)
            c.execute(delete(oauth_codes).where(oauth_codes.c.code_hash == _sha(raw)))
        if row["expires_at"] <= now:
            raise GatewayError("invalid_grant", "Authorization code expired", 400)
        return dict(row)

    @staticmethod
    def _insert_token(connection, raw: str, *, kind: str, client_id: str, subject: str,
                      scope: str, resource: str, expires_at: int, grant_id: str) -> None:
        connection.execute(insert(oauth_tokens).values(
            token_hash=_sha(raw), kind=kind, client_id=client_id, subject=subject,
            scope=scope, resource=resource, expires_at=expires_at,
            created_at=int(time.time()), revoked=False, grant_id=grant_id,
        ))

    def _new_token_pair(self, *, client_id: str, subject: str, scope: str, resource: str,
                        grant_id: str | None = None, connection=None) -> dict:
        now = int(time.time())
        grant_id = grant_id or secrets.token_hex(32)
        access = "ga_" + secrets.token_urlsafe(32)
        tokens = [(access, "access", now + 3600)]
        value = {"access_token": access, "token_type": "Bearer", "expires_in": 3600, "scope": scope}
        if "offline_access" in scope.split():
            refresh = "gr_" + secrets.token_urlsafe(40)
            tokens.append((refresh, "refresh", now + 30 * 86400))
            value["refresh_token"] = refresh
        if connection is None:
            with self.store.transaction() as transaction:
                for raw, kind, expires_at in tokens:
                    self._insert_token(transaction, raw, kind=kind, client_id=client_id,
                                       subject=subject, scope=scope, resource=resource,
                                       expires_at=expires_at, grant_id=grant_id)
        else:
            for raw, kind, expires_at in tokens:
                self._insert_token(connection, raw, kind=kind, client_id=client_id,
                                   subject=subject, scope=scope, resource=resource,
                                   expires_at=expires_at, grant_id=grant_id)
        return value

    @staticmethod
    def _lock_grant_family(connection, grant_id: str) -> None:
        """Serialize refresh and revocation on every currently persisted family row.

        Both operations acquire these row locks in the same token-hash order
        before changing or inserting family members. Under PostgreSQL's
        READ COMMITTED isolation, a waiting revoker's subsequent UPDATE gets
        a fresh statement snapshot and therefore includes a successor inserted
        by the refresh transaction it waited for.
        """
        list(connection.execute(
            select(oauth_tokens.c.token_hash).where(
                oauth_tokens.c.grant_id == grant_id
            ).order_by(oauth_tokens.c.token_hash).with_for_update()
        ).scalars())

    def token(self, form: dict) -> dict:
        grant = form.get("grant_type")
        client_id = form.get("client_id", "")
        self._client(client_id)
        resource = form.get("resource", "")
        if resource != self.resource:
            raise GatewayError("invalid_target", "OAuth resource must match the MCP resource", 400)
        if grant == "authorization_code":
            row = self._consume_code(form.get("code", ""))
            if row["client_id"] != client_id or row["redirect_uri"] != form.get("redirect_uri") or row["resource"] != resource:
                raise GatewayError("invalid_grant", "Authorization code binding mismatch", 400)
            verifier = form.get("code_verifier", "")
            if not isinstance(verifier, str) or not 43 <= len(verifier) <= 128:
                raise GatewayError("invalid_grant", "Valid PKCE verifier is required", 400)
            expected = _b64url(hashlib.sha256(verifier.encode()).digest())
            if not secrets.compare_digest(expected, row["code_challenge"]):
                raise GatewayError("invalid_grant", "PKCE verification failed", 400)
            return self._new_token_pair(client_id=client_id, subject=row["subject"],
                                        scope=row["scope"], resource=resource)
        if grant == "refresh_token":
            raw = form.get("refresh_token", "")
            token_hash = _sha(raw)
            now = int(time.time())
            with self.store.transaction() as c:
                candidate = c.execute(select(oauth_tokens).where(
                    oauth_tokens.c.token_hash == token_hash,
                    oauth_tokens.c.kind == "refresh",
                    oauth_tokens.c.client_id == client_id,
                    oauth_tokens.c.resource == resource,
                )).mappings().first()
                if candidate is None:
                    raise GatewayError("invalid_grant", "Refresh token is invalid or expired", 400)
                if candidate.get("grant_id"):
                    self._lock_grant_family(c, candidate["grant_id"])
                else:
                    c.execute(select(oauth_tokens.c.token_hash).where(
                        oauth_tokens.c.token_hash == token_hash
                    ).with_for_update()).first()
                row = c.execute(select(oauth_tokens).where(
                    oauth_tokens.c.token_hash == token_hash,
                    oauth_tokens.c.kind == "refresh",
                    oauth_tokens.c.client_id == client_id,
                    oauth_tokens.c.resource == resource,
                    oauth_tokens.c.revoked.is_(False),
                    oauth_tokens.c.expires_at > now,
                ).with_for_update()).mappings().first()
                if row is None:
                    raise GatewayError("invalid_grant", "Refresh token is invalid or expired", 400)
                scope = row["scope"]
                if form.get("scope"):
                    narrowed = self._scope(form["scope"])
                    if not set(narrowed.split()).issubset(set(scope.split())):
                        raise GatewayError("invalid_scope", "Refresh scope cannot be expanded", 400)
                    scope = narrowed
                changed = c.execute(update(oauth_tokens).where(
                    oauth_tokens.c.token_hash == token_hash,
                    oauth_tokens.c.kind == "refresh",
                    oauth_tokens.c.client_id == client_id,
                    oauth_tokens.c.resource == resource,
                    oauth_tokens.c.revoked.is_(False),
                ).values(revoked=True))
                if changed.rowcount != 1:
                    raise GatewayError("invalid_grant", "Refresh token is invalid or expired", 400)
                # Consume the presented token and persist its replacement pair
                # in one transaction so revocation cannot land between them.
                value = self._new_token_pair(
                    client_id=client_id, subject=row["subject"], scope=scope,
                    resource=resource, grant_id=row.get("grant_id"), connection=c,
                )
            return value
        raise GatewayError("unsupported_grant_type", "Unsupported OAuth grant type", 400)

    def revoke(self, form: dict) -> None:
        token = form.get("token")
        if not isinstance(token, str) or not token:
            raise GatewayError("invalid_request", "A token is required", 400)
        client_id = form.get("client_id", "")
        # Public PKCE clients have no client secret. Scope lookup to the
        # token's stored client so one client cannot revoke another's
        # credentials. Revocation remains available after a registration
        # expires or a consent-remediation migration resets persistence.
        with self.store.transaction() as c:
            row = c.execute(select(oauth_tokens.c.kind, oauth_tokens.c.grant_id).where(
                oauth_tokens.c.token_hash == _sha(token),
                oauth_tokens.c.client_id == client_id,
            )).mappings().first()
            if row is None:
                return
            if row["kind"] == "refresh" and row.get("grant_id"):
                self._lock_grant_family(c, row["grant_id"])
                c.execute(update(oauth_tokens).where(
                    oauth_tokens.c.grant_id == row["grant_id"],
                    oauth_tokens.c.client_id == client_id,
                ).values(revoked=True))
            else:
                c.execute(select(oauth_tokens.c.token_hash).where(
                    oauth_tokens.c.token_hash == _sha(token),
                    oauth_tokens.c.client_id == client_id,
                ).with_for_update()).first()
                c.execute(update(oauth_tokens).where(
                    oauth_tokens.c.token_hash == _sha(token),
                    oauth_tokens.c.client_id == client_id,
                ).values(revoked=True))

    def verify_access(self, raw: str) -> dict:
        now = int(time.time())
        with self.store.engine.connect() as c:
            row = c.execute(select(oauth_tokens).where(
                oauth_tokens.c.token_hash == _sha(raw),
                oauth_tokens.c.kind == "access",
                oauth_tokens.c.resource == self.resource,
                oauth_tokens.c.revoked.is_(False),
                oauth_tokens.c.expires_at > now,
            )).mappings().first()
        if row is None:
            raise GatewayError("invalid_token", "Invalid or expired access token", 401)
        return {
            "iss": self.issuer, "sub": row["subject"], "aud": self.resource,
            "scope": row["scope"], "iat": row["created_at"], "exp": row["expires_at"]
        }

    def discovery(self) -> dict:
        return {
            "issuer": self.issuer,
            "authorization_endpoint": self.issuer + "/oauth/authorize",
            "token_endpoint": self.issuer + "/oauth/token",
            "registration_endpoint": self.issuer + "/oauth/register",
            "revocation_endpoint": self.issuer + "/oauth/revoke",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "token_endpoint_auth_methods_supported": ["none"],
            "code_challenge_methods_supported": ["S256"],
            "scopes_supported": list(LOCAL_SCOPES),
        }
