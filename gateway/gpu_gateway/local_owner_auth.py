from __future__ import annotations

import hashlib
import secrets
import threading
import time
from dataclasses import dataclass

from sqlalchemy import delete, func, insert, select, update

from .errors import GatewayError
from .oauth_schema import (
    oauth_admin, oauth_bootstrap, oauth_login_budget, oauth_login_source_buckets,
    oauth_sessions,
)
from .opaque_token import digest_opaque_token

LOGIN_SOURCE_ATTEMPTS = 5
LOGIN_SOURCE_WINDOW_SECONDS = 300
LOGIN_SOURCE_BUCKET_LIMIT = 1024
LOGIN_GLOBAL_BURST = 4
LOGIN_TOKEN_SCALE = 1_000_000
LOGIN_GLOBAL_REFILL_MICRO_PER_SECOND = LOGIN_TOKEN_SCALE


def _password_digest(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


@dataclass(frozen=True)
class LocalSession:
    token: str
    csrf: str
    expires_at: int


class LocalOwnerAuth:
    """Owns the single local owner's bootstrap, password, and browser session."""

    def __init__(self, store):
        self.store = store
        self._login_kdf_slots = threading.BoundedSemaphore(2)

    def try_acquire_login_slot(self) -> bool:
        return self._login_kdf_slots.acquire(blocking=False)

    def release_login_slot(self) -> None:
        self._login_kdf_slots.release()

    def configured(self) -> bool:
        with self.store.engine.connect() as connection:
            return connection.execute(
                select(oauth_admin.c.id).where(oauth_admin.c.id == 1)
            ).first() is not None

    def seed_bootstrap(self, token: str, *, ttl_seconds: int = 3600) -> None:
        if not token or ttl_seconds < 60 or ttl_seconds > 86400:
            raise ValueError("invalid bootstrap token or TTL")
        now = int(time.time())
        with self.store.transaction() as connection:
            connection.execute(delete(oauth_bootstrap))
            connection.execute(insert(oauth_bootstrap).values(
                id=1, token_hash=digest_opaque_token(token), expires_at=now + ttl_seconds
            ))

    def bootstrap_admin(self, token: str, password: str) -> None:
        if not isinstance(password, str) or not 12 <= len(password) <= 256:
            raise GatewayError("weak_password", "Password must be 12-256 characters", 400)
        now = int(time.time())
        with self.store.transaction() as connection:
            existing = connection.execute(
                select(oauth_admin.c.id).where(oauth_admin.c.id == 1)
            ).first()
            if existing is not None:
                raise GatewayError("already_configured", "Owner authentication is already configured", 409)
            row = connection.execute(
                select(oauth_bootstrap).where(oauth_bootstrap.c.id == 1).with_for_update()
            ).mappings().first()
            if row is None or row["expires_at"] <= now or not secrets.compare_digest(
                row["token_hash"], digest_opaque_token(token)
            ):
                raise GatewayError("invalid_setup_token", "Setup link is invalid or expired", 401)
            salt = secrets.token_bytes(16)
            digest = _password_digest(password, salt)
            connection.execute(insert(oauth_admin).values(
                id=1, salt_hex=salt.hex(), password_hash_hex=digest.hex(), created_at=now
            ))
            connection.execute(delete(oauth_bootstrap))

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
            character not in "0123456789abcdef" for character in source_hash
        ):
            raise GatewayError("login_source_unavailable", "Sign-in is temporarily unavailable", 503)
        now = int(time.time())
        now_us = int(time.time() * 1_000_000)
        raw = "gs_" + secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        expires = now + 12 * 3600
        denial: GatewayError | None = None
        admin = None
        with self.store.transaction() as connection:
            row = connection.execute(
                select(oauth_admin).where(oauth_admin.c.id == 1)
            ).mappings().first()
            if row is None:
                raise GatewayError("auth_not_configured", "Complete owner setup first", 503)
            budget = connection.execute(select(oauth_login_budget).where(
                oauth_login_budget.c.id == 1
            ).with_for_update()).mappings().first()
            if budget is None:
                raise GatewayError("login_budget_unavailable", "Sign-in is temporarily unavailable", 503)
            connection.execute(delete(oauth_login_source_buckets).where(
                oauth_login_source_buckets.c.expires_at <= now
            ))
            source = connection.execute(select(oauth_login_source_buckets).where(
                oauth_login_source_buckets.c.source_hash == source_hash
            ).with_for_update()).mappings().first()
            if source is not None and source["attempts"] >= LOGIN_SOURCE_ATTEMPTS:
                denial = GatewayError(
                    "login_rate_limited", "Too many sign-in attempts from this network; try again later", 429,
                    headers={"Retry-After": str(LOGIN_SOURCE_WINDOW_SECONDS)},
                )
            elif source is None and connection.execute(
                select(func.count()).select_from(oauth_login_source_buckets)
            ).scalar_one() >= LOGIN_SOURCE_BUCKET_LIMIT:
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
                    connection.execute(update(oauth_login_budget).where(
                        oauth_login_budget.c.id == 1
                    ).values(tokens_micro=tokens - LOGIN_TOKEN_SCALE,
                             updated_at_us=max(now_us, budget["updated_at_us"])))
                    if source is None:
                        connection.execute(insert(oauth_login_source_buckets).values(
                            source_hash=source_hash, attempts=1, window_started=now,
                            expires_at=now + LOGIN_SOURCE_WINDOW_SECONDS,
                        ))
                    else:
                        connection.execute(update(oauth_login_source_buckets).where(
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
        with self.store.transaction() as connection:
            current = connection.execute(
                select(oauth_admin).where(oauth_admin.c.id == 1)
            ).mappings().first()
            if (current is None or current["salt_hex"] != admin["salt_hex"] or
                    current["password_hash_hex"] != admin["password_hash_hex"]):
                raise GatewayError("invalid_credentials", "Invalid credentials", 401)
            connection.execute(delete(oauth_sessions).where(oauth_sessions.c.expires_at <= now))
            connection.execute(insert(oauth_sessions).values(
                token_hash=digest_opaque_token(raw), csrf=csrf, expires_at=expires, created_at=now
            ))
        return LocalSession(raw, csrf, expires)

    def session(self, raw: str) -> dict:
        now = int(time.time())
        if not isinstance(raw, str) or not raw:
            raise GatewayError("invalid_session", "Sign in again", 401)
        with self.store.engine.connect() as connection:
            row = connection.execute(select(oauth_sessions).where(
                oauth_sessions.c.token_hash == digest_opaque_token(raw),
                oauth_sessions.c.expires_at > now,
            )).mappings().first()
        if row is None:
            raise GatewayError("invalid_session", "Sign in again", 401)
        return {"sub": "owner", "csrf": row["csrf"], "expires_at": row["expires_at"]}

    def logout(self, raw: str) -> None:
        if not raw:
            return
        with self.store.transaction() as connection:
            connection.execute(delete(oauth_sessions).where(
                oauth_sessions.c.token_hash == digest_opaque_token(raw)
            ))
