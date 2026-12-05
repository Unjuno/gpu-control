"""Dynamic client registration lifecycle contracts."""

from contextlib import contextmanager
import secrets
import threading
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from gpu_gateway.app import create_app
from gpu_gateway.auth import Auth
from gpu_gateway.config import Settings
from gpu_gateway.workload_config import Workload
from gpu_gateway.local_oauth import LocalOAuth, oauth_clients, oauth_codes, oauth_tokens
from gpu_gateway.service import ExperimentService, GatewayError
from gpu_gateway.store import Store
from gpu_gateway.oauth_pkce import s256_code_challenge as challenge


def test_expired_provisional_dcr_client_is_pruned_on_registration(tmp_path, monkeypatch):
    now = [1_800_000_000]
    monkeypatch.setattr("gpu_gateway.local_oauth.time.time", lambda: now[0])
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'provisional-client.db'}",
        public_url="https://gateway.example",
    )
    store = Store(settings.database_url)
    store.initialize()
    local = Auth(settings, store=store).local
    first = local.register_client({
        "client_name": "Unapproved temporary connection",
        "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"],
    })["client_id"]
    now[0] += 3601
    local.register_client({
        "client_name": "Next temporary connection",
        "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"],
    })
    with store.engine.connect() as connection:
        assert connection.execute(select(oauth_clients.c.client_id).where(
            oauth_clients.c.client_id == first
        )).first() is None


def test_dcr_registration_is_idempotent_and_reclaimable(tmp_path):
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'dcr.db'}", public_url="https://gateway.example")
    store = Store(settings.database_url)
    store.initialize()
    service = ExperimentService(store, settings, {"demo": Workload(provider="demo")})
    auth = Auth(settings, store=store)
    auth.owner_auth.seed_bootstrap("bootstrap-secret")
    auth.owner_auth.bootstrap_admin("bootstrap-secret", "correct horse battery staple")
    client = TestClient(create_app(settings, service=service, auth=auth), base_url="https://gateway.example")
    payload = {"client_name":"ChatGPT","redirect_uris":["https://chatgpt.com/connector_platform_oauth_redirect"]}
    first = client.post("/oauth/register", json=payload)
    second = client.post("/oauth/register", json=payload)
    assert first.status_code == 201 and second.status_code == 201
    assert first.json()["client_id"] == second.json()["client_id"]
