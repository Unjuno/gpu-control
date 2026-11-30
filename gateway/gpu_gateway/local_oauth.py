from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
from urllib.parse import urlsplit

from sqlalchemy import delete, func, insert, or_, select, update

from .errors import GatewayError
from .oauth_schema import (
    oauth_clients, oauth_codes, oauth_tokens,
)
from .opaque_token import digest_opaque_token
from .scopes import EXPERIMENTS_READ, LOCAL_OAUTH_SCOPES, OFFLINE_ACCESS

def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


class LocalOAuth:
    """Owns public-client OAuth registration, consent, and token lifecycle."""

    def __init__(self, settings, store, owner_auth):
        self.settings = settings
        self.store = store
        self.owner_auth = owner_auth

    @property
    def issuer(self) -> str:
        return self.settings.public_url.rstrip("/")

    @property
    def resource(self) -> str:
        return self.settings.resource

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

    def register_client(self, payload: dict) -> dict:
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
            c.execute(delete(oauth_clients).where(
                oauth_clients.c.persistent.is_(False), oauth_clients.c.expires_at <= now,
            ))
            existing = c.execute(select(oauth_clients).where(
                oauth_clients.c.client_id == client_id
            ).with_for_update()).mappings().first()
            if existing is None:
                c.execute(insert(oauth_clients).values(
                    client_id=client_id, redirect_uris=redirect_uris, client_name=name,
                    created_at=now, expires_at=expires_at, persistent=False,
                ))
            else:
                c.execute(update(oauth_clients).where(
                    oauth_clients.c.client_id == client_id
                ).values(expires_at=expires_at))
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
        requested = [x for x in (value or EXPERIMENTS_READ).split() if x]
        if not requested or any(x not in LOCAL_OAUTH_SCOPES for x in requested):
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
        self.owner_auth.session(session_token)
        scope = self._scope(params.get("scope"))
        if (not isinstance(state, str) or len(state) > 2048 or
                any(ord(char) < 0x20 or ord(char) == 0x7f for char in state)):
            raise GatewayError("invalid_request", "Invalid OAuth state", 400)
        return {"client_id": client_id, "client_name": client["client_name"],
                "redirect_uri": redirect_uri, "scope": scope, "state": state}

    def authorize(self, params: dict, session_token: str, csrf: str = "",
                  decision: str = "") -> str:
        details = self.authorization_details(params, session_token)
        expected_csrf = self.owner_auth.session(session_token)["csrf"]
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
                code_hash=digest_opaque_token(raw), client_id=details["client_id"], redirect_uri=details["redirect_uri"],
                scope=details["scope"], resource=self.resource,
                code_challenge=params["code_challenge"],
                subject="owner", expires_at=now + 300, created_at=now
            ))
        return raw

    def _consume_code(self, raw: str) -> dict:
        now = int(time.time())
        with self.store.transaction() as c:
            row = c.execute(select(oauth_codes).where(
                oauth_codes.c.code_hash == digest_opaque_token(raw)
            ).with_for_update()).mappings().first()
            if row is None:
                raise GatewayError("invalid_grant", "Authorization code is invalid", 400)
            c.execute(delete(oauth_codes).where(oauth_codes.c.code_hash == digest_opaque_token(raw)))
        if row["expires_at"] <= now:
            raise GatewayError("invalid_grant", "Authorization code expired", 400)
        return dict(row)

    @staticmethod
    def _insert_token(connection, raw: str, *, kind: str, client_id: str, subject: str,
                      scope: str, resource: str, expires_at: int, grant_id: str) -> None:
        connection.execute(insert(oauth_tokens).values(
            token_hash=digest_opaque_token(raw), kind=kind, client_id=client_id, subject=subject,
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
        if OFFLINE_ACCESS in scope.split():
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
            token_hash = digest_opaque_token(raw)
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
                oauth_tokens.c.token_hash == digest_opaque_token(token),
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
                    oauth_tokens.c.token_hash == digest_opaque_token(token),
                    oauth_tokens.c.client_id == client_id,
                ).with_for_update()).first()
                c.execute(update(oauth_tokens).where(
                    oauth_tokens.c.token_hash == digest_opaque_token(token),
                    oauth_tokens.c.client_id == client_id,
                ).values(revoked=True))

    def verify_access(self, raw: str) -> dict:
        now = int(time.time())
        with self.store.engine.connect() as c:
            row = c.execute(select(oauth_tokens).where(
                oauth_tokens.c.token_hash == digest_opaque_token(raw),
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
            "scopes_supported": list(LOCAL_OAUTH_SCOPES),
        }
