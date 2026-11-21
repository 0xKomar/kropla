from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from kowr_api import analysis_runner, parcels, uldk
from kowr_api.main import app
from tests.synthetic import raw_report

ROW = (
    "260305_5.0022.271/2|świętokrzyskie|kazimierski|Skalbmierz|Zakrzów|271/2|"
    "SRID=4326;POLYGON((20.0 50.0,20.0014 50.0,20.0014 50.0009,20.0 50.0009,20.0 50.0))"
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_crops_have_polish_labels(client: TestClient) -> None:
    response = client.get("/api/crops")
    assert response.status_code == 200
    crops = {c["code"]: c["label"] for c in response.json()}
    assert crops["winter_wheat"] == "Pszenica ozima"
    assert len(crops) == 7


def test_report_uses_runner_and_builds(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, date, str]] = []

    def fake(parcel_id: str, day: date, crop: str) -> tuple[dict[str, Any], float]:
        calls.append((parcel_id, day, crop))
        return raw_report(), 6.3

    monkeypatch.setattr(analysis_runner, "run_report", fake)
    response = client.get(
        "/api/report", params={"parcel_id": "260305_5.0022.271/2", "crop": "winter_wheat"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["parcel"]["id"] == "260305_5.0022.271/2"
    assert body["compute_seconds"] == 6.3
    assert calls == [("260305_5.0022.271/2", date.today(), "winter_wheat")]


@pytest.mark.parametrize(
    ("day", "fragment"),
    [
        (date.today() + timedelta(days=1), "z przyszłości"),
        (date.today() - timedelta(days=11 * 366), "ostatnich 10 latach"),
    ],
)
def test_report_rejects_dates(client: TestClient, day: date, fragment: str) -> None:
    response = client.get(
        "/api/report", params={"parcel_id": "260305_5.0022.271/2", "date": day.isoformat()}
    )
    assert response.status_code == 422
    assert fragment in response.json()["detail"]


def test_report_maps_runner_errors(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*_: Any) -> tuple[dict[str, Any], float]:
        raise analysis_runner.AnalysisError(
            404, "Nie znaleziono działki o podanym identyfikatorze."
        )

    monkeypatch.setattr(analysis_runner, "run_report", missing)
    response = client.get("/api/report", params={"parcel_id": "260305_5.0022.999/9"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Nie znaleziono działki o podanym identyfikatorze."}


def test_parcel_search_by_id_and_name(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict[str, str]] = []

    def fake_fetch(params: dict[str, str]) -> list[str]:
        seen.append(params)
        if params["request"] == "GetParcelByIdOrNr":
            if params["id"] != "Zakrzów 271/2":
                return ["-1 brak wyników"]
            return ["2", ROW.replace("Skalbmierz", "Wojnicz").replace("260305", "121613"), ROW]
        return ["0", ROW]

    monkeypatch.setattr(uldk, "_fetch", fake_fetch)
    response = client.get("/api/parcels/search", params={"q": "260305_5.0022.271/2"})
    assert response.status_code == 200
    body = response.json()
    assert body["number"] == "271/2" and body["precinct"] == "Zakrzów"
    assert body["geometry"]["type"] == "Polygon"
    assert 0.95 < body["area_ha"] < 1.05
    assert seen[-1]["srid"] == "4326"

    for q in ("Zakrzów Skalbmierz 271/2", "Skalbmierz Zakrzów 271/2"):
        response = client.get("/api/parcels/search", params={"q": q})
        assert response.status_code == 200, q
        assert response.json()["commune"] == "Skalbmierz"
        assert seen[-1]["id"] == "Zakrzów 271/2"

    response = client.get("/api/parcels/search", params={"q": "Zakrzów 271/2"})
    assert response.status_code == 404
    detail = response.json()["detail"]
    assert "gm. Wojnicz" in detail and "gm. Skalbmierz" in detail


def test_parcel_at_not_found_and_down(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(uldk, "_fetch", lambda params: ["-1 brak wyników"])
    response = client.get("/api/parcels/at", params={"lon": 20.0, "lat": 50.0})
    assert response.status_code == 404

    def down(params: dict[str, str]) -> list[str]:
        raise uldk.UldkError("timeout")

    monkeypatch.setattr(uldk, "_fetch", down)
    response = client.get("/api/parcels/at", params={"lon": 20.0, "lat": 50.0})
    assert response.status_code == 502
    assert "ULDK" in response.json()["detail"]


def test_wkt_and_area() -> None:
    polys = uldk.parse_wkt(
        "MULTIPOLYGON(((20 50,20.001 50,20.001 50.001,20 50.001,20 50)),"
        "((21 50,21.001 50,21.001 50.001,21 50)))"
    )
    assert len(polys) == 2 and polys[1][0][0] == polys[1][0][-1]
    # 0.001° x 0.001° at 50°N ~ 71.7 m x 111.2 m
    one = uldk.area_m2([polys[0]])
    assert 7900 < one < 8050
    lon, lat = uldk.centroid([polys[0]])
    assert abs(lon - 20.0005) < 1e-6 and abs(lat - 50.0005) < 1e-6


def test_earliest_date_handles_leap_day() -> None:
    assert parcels.earliest_date(date(2028, 2, 29)) == date(2018, 2, 28)


def test_runner_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    analysis_runner.clear_cache()
    runs: list[str] = []

    def fake_run(parcel_id: str, day: date, crop: str) -> tuple[dict[str, Any], float]:
        runs.append(parcel_id)
        return {"ok": True}, 1.0

    monkeypatch.setattr(analysis_runner, "_run", fake_run)
    day = date(2026, 6, 1)
    assert analysis_runner.run_report("a", day, "maize")[0] == {"ok": True}
    analysis_runner.run_report("a", day, "maize")
    analysis_runner.run_report("a", day, "potato")
    assert runs == ["a", "a"]
    analysis_runner.clear_cache()
