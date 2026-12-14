from threading import Event
from time import perf_counter

from fastapi.testclient import TestClient
from test_api import production_settings

from app.main import create_app
from app.readiness import MAX_SAMPLE_AGE, Readiness


def test_render_probes_respond_while_neon_check_is_blocked(monkeypatch):
    started = Event()
    release = Event()

    def slow_database(_):
        started.set()
        release.wait(timeout=5)

    monkeypatch.setattr("app.readiness.verify_readiness", slow_database)
    app = create_app(production_settings())
    with TestClient(app, base_url="http://jebicloudops-api.onrender.com:10000") as client:
        try:
            assert started.wait(timeout=2)
            start = perf_counter()
            assert client.get("/health", follow_redirects=False).status_code == 200
            ready = client.get("/readyz", follow_redirects=False)
            assert ready.status_code == 503
            assert ready.json() == {"status": "unavailable", "mode": "production"}
            assert perf_counter() - start < 2
            assert client.get("/api/auth/me").status_code == 401
        finally:
            release.set()


def test_stale_readiness_is_not_reported_as_healthy(monkeypatch):
    state = Readiness()
    state.outcome = "ready"
    state.checked_at = 10
    monkeypatch.setattr("app.readiness.monotonic", lambda: 10 + MAX_SAMPLE_AGE)
    assert not state.ready
