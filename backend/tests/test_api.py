from hashlib import sha256
from hmac import new as sign
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.security import RateLimiter, get_actor, redact


def login(client, identity=None):
    headers = {"Authorization": f"Bearer demo:{identity or uuid4()}"}
    response = client.get("/api/teams", headers=headers)
    assert response.status_code == 200, response.text
    return headers, "/api/teams/" + response.json()[0]["id"]


@pytest.fixture
def client(tmp_path):
    settings = Settings(demo_database_url="sqlite:///" + (tmp_path / "test.db").as_posix())
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_authentication_and_demo_overview(client):
    assert client.get("/health").json() == {"status": "ok", "mode": "demo"}
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer fake"}).status_code == 401
    headers, path = login(client)
    overview = client.get(path + "/overview", headers=headers).json()
    assert overview["demo"] and overview["projects"] == 4
    assert len(overview["metrics"]) == 24
    assert sum(day["count"] for day in overview["frequency"]) >= 24
    assert len({day["count"] for day in overview["frequency"]}) > 1
    assert "jebicloudops_http_requests_total" in client.get("/metrics").text


def test_project_crud_persistence_and_tenant_isolation(client):
    identity = uuid4()
    headers, path = login(client, identity)
    outsider, other_path = login(client)
    data = {
        "name": "Project One",
        "repository_url": "https://github.com/example/workspace",
        "framework": "FastAPI",
    }
    reply = client.post(path + "/projects", headers=headers, json=data)
    assert reply.status_code == 201, reply.text
    identifier = reply.json()["id"]
    detail = path + "/projects/" + identifier
    for url in [detail, other_path + "/projects/" + identifier]:
        assert client.get(url, headers=outsider).status_code == 404
    assert client.get(detail, headers=headers).json()["name"] == "Project One"
    assert login(client, identity)[1] == path
    data["name"] = "Updated Project"
    updated = client.put(detail, headers=headers, json=data)
    assert updated.json()["activity"][0]["action"] == "project.updated"
    assert client.delete(detail, headers=headers).status_code == 204
    assert client.get(detail, headers=headers).status_code == 404
    assert (
        client.post(
            path + "/projects",
            headers=headers,
            json={
                "name": "Unsafe URL",
                "repository_url": "http://127.0.0.1/internal",
            },
        ).status_code
        == 422
    )


def test_invited_viewer_is_read_only(client):
    owner, path = login(client)
    viewer, _ = login(client)
    reply = client.post(
        path + "/invitations", headers=owner, json={"email": "viewer@example.com", "role": "viewer"}
    )
    assert reply.status_code == 201
    token = {"token": reply.json()["token"]}
    assert client.post("/api/invitations/accept", headers=viewer, json=token).status_code == 200
    assert client.post("/api/invitations/accept", headers=viewer, json=token).status_code == 404
    assert client.get(path + "/projects", headers=viewer).status_code == 200
    assert client.post(path + "/projects", headers=viewer, json={"name": "Forbidden"}).status_code == 403
    assert client.get(path + "/audit", headers=viewer).status_code == 403
    assert (
        client.post(
            path + "/invitations", headers=viewer, json={"email": "a@b.com", "role": "admin"}
        ).status_code
        == 403
    )
    member = next(
        row for row in client.get(path + "/members", headers=owner).json() if row["role"] == "viewer"
    )
    assert (
        client.put(path + "/members/" + member["id"], headers=owner, json={"role": "developer"}).status_code
        == 200
    )
    assert client.post(path + "/projects", headers=viewer, json={"name": "Now writable"}).status_code == 201
    assert client.delete(path + "/members/" + member["id"], headers=owner).status_code == 204
    assert client.get(path + "/projects", headers=viewer).status_code == 404


def test_deployment_lifecycle_and_logs(client):
    headers, path = login(client)
    project = client.get(path + "/projects", headers=headers).json()[0]["id"]
    deploy = path + "/projects/" + project + "/deployments"
    assert client.post(deploy, headers=headers, json={"use_provider": True}).status_code == 409
    reply = client.post(deploy, headers=headers, json={"environment": "staging"})
    assert reply.status_code == 201, reply.text
    row = reply.json()
    assert (row["status"], row["source"], row["environment"], row["url"]) == (
        "success",
        "demo",
        "staging",
        "",
    )
    assert client.get(path + "/logs?deployment=" + row["id"], headers=headers).json()[0]["severity"] == "info"
    deployment = path + "/deployments/" + row["id"]
    for action in ["redeploy", "rollback"]:
        result = client.post(deployment + "/" + action, headers=headers).json()
        assert result["id"] != row["id"] and result["revision"] == row["revision"]
    assert any(
        "demo deployment success" in item["message"]
        for item in client.get(path + "/notifications", headers=headers).json()
    )
    assert client.put(path + "/notifications/read", headers=headers).status_code == 200
    assert all(item["read"] for item in client.get(path + "/notifications", headers=headers).json())


def test_secrets_are_encrypted_and_never_serialized(client):
    headers, path = login(client)
    project = client.get(path + "/projects", headers=headers).json()[0]["id"]
    value = "deliberately-test-only-value"
    reply = client.post(
        path + "/variables/" + project,
        headers=headers,
        json={"name": "DATABASE_PASSWORD", "value": value, "environment": "production"},
    )
    assert reply.status_code == 201, reply.text
    variable = reply.json()["id"]
    with client.app.state.engine.connect() as connection:
        from sqlalchemy import text

        stored = connection.execute(text("select ciphertext from environment_variables")).scalar_one()
    assert value not in stored and client.app.state.cipher.decrypt(stored.encode()).decode() == value
    public = client.get(path + "/variables", headers=headers)
    assert value not in public.text and "ciphertext" not in public.text
    invalid = client.post(
        path + "/variables/" + project, headers=headers, json={"name": value, "value": value}
    )
    assert invalid.status_code == 422 and value not in invalid.text
    assert client.delete(path + "/variable/" + variable, headers=headers).status_code == 204
    assert redact("password=super-secret-token Bearer ghp_example1234567890") == "[REDACTED] [REDACTED]"


def production_settings(**values):
    return Settings(
        app_mode="production",
        supabase_url="https://demo.supabase.co",
        supabase_service_role_key="test-only",
        database_url="postgresql://localhost/test",
        secret_encryption_key=Fernet.generate_key().decode(),
        cors_origins="https://app.example.com",
        **values,
    )


def test_production_identity_verification(monkeypatch):
    from types import SimpleNamespace

    settings = production_settings()
    subject = str(uuid4())
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(settings=settings)),
        headers={"authorization": "Bearer test-access-token"},
    )
    monkeypatch.setattr(
        "app.security.httpx.get",
        lambda *args, **kwargs: httpx.Response(
            200,
            json={"id": subject, "email": "user@example.com", "email_confirmed_at": "2026-12-13T00:00:00Z"},
        ),
    )
    assert get_actor(request).id == subject
    monkeypatch.setattr("app.security.httpx.get", lambda *args, **kwargs: httpx.Response(401))
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as error:
        get_actor(request)
    assert error.value.status_code == 401


def test_webhook_requires_a_matching_signature(tmp_path, monkeypatch):
    from app import store

    real_make_engine = store.make_engine
    demo = Settings(demo_database_url="sqlite:///" + (tmp_path / "webhooks.db").as_posix())
    monkeypatch.setattr(store, "make_engine", lambda settings: real_make_engine(demo))
    app = create_app(production_settings(github_webhook_secret="test-webhook-secret"))
    body = b'{"action":"completed"}'
    signature = sign(b"test-webhook-secret", body, sha256).hexdigest()
    with TestClient(app) as client:
        assert client.post("/api/webhooks/github", content=body).status_code == 401
        assert (
            client.post(
                "/api/webhooks/github", content=body, headers={"X-Hub-Signature-256": "sha256=" + signature}
            ).status_code
            == 202
        )
        assert client.get("/metrics").status_code == 404


def test_rate_limiter():
    limiter = RateLimiter("")
    assert limiter.allow("identity", 1)
    assert not limiter.allow("identity", 1)
    assert limiter.allow("another identity", 1)


def test_render_adapter_contract(tmp_path, monkeypatch):
    from app import store
    from app.security import Actor

    make_engine = store.make_engine
    database = Settings(demo_database_url="sqlite:///" + (tmp_path / "render.db").as_posix())
    monkeypatch.setattr(store, "make_engine", lambda settings: make_engine(database))
    revision = "a" * 40
    requests = []

    def provider(method, url, headers, **options):
        requests.append((method, url, options))
        assert headers["Authorization"] == "Bearer test-render-key"
        if method == "POST":
            return {"id": "dep-example", "commit": {"id": revision}}
        if url.endswith("/deploys/dep-example"):
            return {
                "status": "live",
                "commit": {"id": revision},
                "createdAt": "2026-12-13T00:00:00Z",
                "finishedAt": "2026-12-13T00:00:30Z",
            }
        return {"serviceDetails": {"url": "https://example.onrender.com"}}

    monkeypatch.setattr("app.operations.outbound", provider)
    settings = production_settings(render_api_key="test-render-key")
    app = create_app(settings)
    actor = Actor(str(uuid4()), "owner@example.com")
    app.dependency_overrides[get_actor] = lambda: actor
    with TestClient(app) as client:
        team_id = client.get("/api/teams").json()[0]["id"]
        root = "/api/teams/" + team_id
        project_id = client.post(root + "/projects", json={"name": "Bound project"}).json()["id"]
        settings.render_services[project_id] = "srv-example"
        request = client.post(root + "/projects/" + project_id + "/deployments", json={"use_provider": True})
        assert request.status_code == 201, request.text
        row = request.json()
        assert row["source"] == "render" and row["status"] == "building"
        run = root + "/deployments/" + row["id"]
        refreshed = client.post(run + "/refresh").json()
        assert (refreshed["status"], refreshed["duration_seconds"], refreshed["url"]) == (
            "success",
            "30",
            "https://example.onrender.com",
        )
        assert client.post(run + "/rollback").status_code == 201
        assert requests[-1][1].endswith("/rollback") and requests[-1][2]["json"] == {
            "deployId": "dep-example"
        }
