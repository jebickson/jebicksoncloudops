from secrets import token_hex
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import store
from app.config import Settings, postgres_url
from app.main import create_app
from app.security import ISSUER, cookie_name

APP_ORIGIN = "https://app.example.com"
PASSWORD = "Testing-Correct-Horse-74!"


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    make_engine = store.make_engine
    demo_settings = Settings(demo_database_url="sqlite:///" + (tmp_path / "accounts.db").as_posix())
    monkeypatch.setattr(store, "make_engine", lambda _: make_engine(demo_settings))

    def client(**optional):
        settings = Settings(
            app_mode="production",
            database_url="postgresql://localhost/test?sslmode=require",
            app_url=APP_ORIGIN,
            cors_origins=APP_ORIGIN,
            jwt_secret_key=token_hex(32),
            secret_encryption_key=Fernet.generate_key().decode(),
            **optional,
        )
        return TestClient(create_app(settings), base_url=APP_ORIGIN, headers={"Origin": APP_ORIGIN})

    return client


def register(client, email="developer@example.com", password=PASSWORD):
    return client.post("/api/auth/register", json={"email": email, "password": password})


def test_registration_login_logout_and_csrf(make_client):
    with make_client() as client:
        assert client.get("/api/auth/me").status_code == 401
        assert client.post("/api/auth/demo", json={}).status_code == 404
        assert (
            client.post(
                "/api/auth/register",
                headers={"Origin": "https://untrusted.example"},
                json={"email": "developer@example.com", "password": PASSWORD},
            ).status_code
            == 403
        )
        result = register(client, email="Developer@example.com")
        assert result.status_code == 201 and result.json() == {"verification_required": False}
        cookies = result.headers.get_list("set-cookie")
        assert len(cookies) == 2
        assert all(
            value.startswith("__Host-jebi-")
            and "HttpOnly" in value
            and "Secure" in value
            and "SameSite=lax" in value
            and "Domain=" not in value
            for value in cookies
        )
        assert client.get("/api/auth/me").json()["email"] == "developer@example.com"
        with client.app.state.engine.connect() as connection:
            stored = connection.scalar(select(store.users.c.password_hash))
            refresh_hash = connection.scalar(select(store.refresh_tokens.c.token_hash))
        assert stored.startswith("$argon2id$") and PASSWORD not in stored
        assert refresh_hash != client.cookies.get("__Host-jebi-refresh")
        assert register(client).status_code == 409
        prior_access = client.cookies.get("__Host-jebi-access")
        assert client.post("/api/auth/logout", headers={"Origin": "null"}).status_code == 403
        assert client.post("/api/auth/logout").status_code == 200
        assert (
            client.get("/api/me", headers={"Cookie": f"__Host-jebi-access={prior_access}"}).status_code == 401
        )
        assert (
            client.post(
                "/api/auth/login", json={"email": "developer@example.com", "password": "incorrect"}
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/login", json={"email": "developer@example.com", "password": PASSWORD}
            ).status_code
            == 200
        )
        assert client.get("/api/me").json()["demo"] is False


def test_expired_access_refresh_rotation_and_replay(make_client):
    with make_client() as client:
        assert register(client).status_code == 201
        config = client.app.state.settings
        access_cookie = cookie_name(config, "access")
        refresh_cookie = cookie_name(config, "refresh")
        first_refresh = client.cookies.get(refresh_cookie)
        original = jwt.decode(
            client.cookies.get(access_cookie),
            config.jwt_secret_key,
            algorithms=["HS256"],
            issuer=ISSUER,
            audience="workspace",
        )
        expired = jwt.encode(dict(original, exp=1), config.jwt_secret_key, algorithm="HS256")
        assert client.get("/api/auth/me", headers={"Cookie": f"{access_cookie}={expired}"}).status_code == 401
        assert client.post("/api/auth/refresh").status_code == 200
        second_refresh = client.cookies.get(refresh_cookie)
        assert first_refresh != second_refresh
        assert client.get("/api/auth/me").status_code == 200
        assert (
            client.post(
                "/api/auth/refresh", headers={"Cookie": f"{refresh_cookie}={first_refresh}"}
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/refresh", headers={"Cookie": f"{refresh_cookie}={second_refresh}"}
            ).status_code
            == 401
        )
        assert client.get("/api/auth/me").status_code == 401


def test_email_verification_reset_and_password_change(make_client, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.auth.send_email", lambda config, email, purpose, token: sent.append((email, purpose, token))
    )
    with make_client(smtp_host="smtp.example.com", smtp_from_email="no-reply@example.com") as client:
        assert register(client).json()["verification_required"]
        assert sent[-1][:2] == ("developer@example.com", "verify")
        verify = sent[-1][-1]
        assert client.get("/api/auth/me").status_code == 401
        assert (
            client.post("/api/auth/verify-email", json={"token": verify, "password": PASSWORD}).status_code
            == 200
        )
        assert (
            client.post("/api/auth/verify-email", json={"token": verify, "password": PASSWORD}).status_code
            == 400
        )
        assert (
            client.post(
                "/api/auth/login", json={"email": "developer@example.com", "password": PASSWORD}
            ).status_code
            == 200
        )
        assert client.post("/api/auth/forgot-password", json={"email": "unknown@example.com"}).json() == {
            "status": "accepted"
        }
        assert (
            client.post("/api/auth/forgot-password", json={"email": "developer@example.com"}).status_code
            == 202
        )
        assert sent[-1][:2] == ("developer@example.com", "reset")
        reset = sent[-1][-1]
        updated_password = "A-different-passphrase-99!"
        assert (
            client.post(
                "/api/auth/reset-password", json={"token": reset, "password": updated_password}
            ).status_code
            == 200
        )
        assert client.get("/api/auth/me").status_code == 401
        assert (
            client.post(
                "/api/auth/login", json={"email": "developer@example.com", "password": PASSWORD}
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/login", json={"email": "developer@example.com", "password": updated_password}
            ).status_code
            == 200
        )
        assert (
            client.put(
                "/api/auth/password", json={"current_password": updated_password, "password": PASSWORD}
            ).status_code
            == 200
        )
        assert client.get("/api/auth/me").status_code == 200


def test_oauth_requires_cookie_bound_state_and_matches_verified_identity(make_client, monkeypatch):
    monkeypatch.setattr("app.auth.github_identity", lambda *args: ("12345", "github@example.com"))
    with make_client(github_client_id="test-client", github_client_secret=token_hex(32)) as client:
        kickoff = client.get("/api/auth/github", follow_redirects=False)
        assert kickoff.status_code == 303
        query = parse_qs(urlsplit(kickoff.headers["location"]).query)
        assert query["code_challenge_method"] == ["S256"]
        wrong = client.get("/api/auth/github/callback?code=example&state=wrong", follow_redirects=False)
        assert wrong.headers["location"].endswith("?error=github")
        assert client.get("/api/auth/me").status_code == 401
        kickoff = client.get("/api/auth/github", follow_redirects=False)
        state = parse_qs(urlsplit(kickoff.headers["location"]).query)["state"][0]
        callback = client.get(f"/api/auth/github/callback?code=example&state={state}", follow_redirects=False)
        assert callback.headers["location"].endswith("/workspace/overview")
        assert client.get("/api/auth/me").json()["email"] == "github@example.com"


def test_postgres_url_requires_tls_and_direct_migration_endpoint():
    pooled = "postgresql://reader@ep-demo-pooler.neon.tech/neondb?sslmode=require&channel_binding=require"
    assert postgres_url(pooled).drivername == "postgresql+psycopg"
    assert postgres_url(pooled).query["channel_binding"] == "require"
    with pytest.raises(ValueError, match="direct"):
        postgres_url(pooled, direct=True)
    with pytest.raises(ValueError, match="TLS"):
        postgres_url("postgresql://reader@localhost/test?sslmode=disable")
    assert postgres_url("postgresql://reader@localhost/test").query["sslmode"] == "verify-full"
