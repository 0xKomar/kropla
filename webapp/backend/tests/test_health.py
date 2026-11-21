from fastapi.testclient import TestClient

from kowr_api.main import app


def test_health_reports_api_is_available() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
