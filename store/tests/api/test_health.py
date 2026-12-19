from fastapi.testclient import TestClient

from api.deps import get_db
from main import app


class _FakeDb:
    def __init__(self, ok: bool) -> None:
        self._ok = ok

    async def ping(self) -> bool:
        return self._ok


def test_health_ok_and_request_id_header():
    app.dependency_overrides[get_db] = lambda: _FakeDb(ok=True)
    try:
        client = TestClient(app)
        resp = client.get("/health", headers={"X-Request-ID": "req-123"})
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok", "database": "ok"}
        assert resp.headers["X-Request-ID"] == "req-123"
    finally:
        app.dependency_overrides.clear()


def test_health_returns_503_when_db_unreachable():
    app.dependency_overrides[get_db] = lambda: _FakeDb(ok=False)
    try:
        client = TestClient(app)
        resp = client.get("/health")
        assert resp.status_code == 503
        assert resp.json()["error"]["type"] == "DatabaseUnavailableError"
    finally:
        app.dependency_overrides.clear()
