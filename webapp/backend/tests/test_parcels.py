import json
from collections.abc import Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from kowr_api import analysis_runner, parcels, uldk, uldk_transport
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
    calls: list[tuple[str, date, str, str]] = []

    def fake(
        parcel_id: str, day: date, crop: str, terrain_mode: str
    ) -> tuple[dict[str, Any], float]:
        calls.append((parcel_id, day, crop, terrain_mode))
        raw = raw_report()
        raw["timing_s"] = {
            "startup": 0.2,
            "total": 5.8,
            "terrain": 4.5,
            "pond_relations": 0.09,
            "bdot_prepare": 0.12,
            "regional_swi": -1,
            "terrain_detail": {"dem": 3.4, "flow": 0.8},
        }
        return raw, 6.3

    monkeypatch.setattr(analysis_runner, "run_report", fake)
    response = client.get(
        "/api/report", params={"parcel_id": "260305_5.0022.271/2", "crop": "winter_wheat"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["parcel"]["id"] == "260305_5.0022.271/2"
    assert body["compute_seconds"] == 6.3
    assert response.headers["Server-Timing"] == (
        "report;dur=6300.0, startup;dur=200.0, model;dur=5800.0, terrain;dur=4500.0, "
        "pond_relations;dur=90.0, bdot;dur=120.0, nmt;dur=3400.0, flow;dur=800.0"
    )
    assert calls == [("260305_5.0022.271/2", date.today(), "winter_wheat", "overview")]


def test_overview_report_keeps_water_and_omits_unreliable_local_advice(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(parcel_id: str, day: date, crop: str, mode: str) -> tuple[dict[str, Any], float]:
        assert mode == "overview"
        raw = raw_report()
        raw["terrain_mode"] = mode
        return raw, 5.0

    monkeypatch.setattr(analysis_runner, "run_report", run)
    response = client.get(
        "/api/report", params={"parcel_id": "260305_5.0022.271/2", "terrain_mode": "overview"}
    )
    assert response.status_code == 200
    report = response.json()
    assert report["terrain_mode"] == "overview"
    assert report["water"]["status"] == "available"
    assert all(risk["kind"] in {"drought", "wind"} for risk in report["risks"])
    assert all(action["kind"] == "soil" for action in report["actions"])
    assert all(layer["id"] != "flow" for layer in report["layers"])
    assert "5 m" in report["limitations"][0]
    terrain = [src for src in report["sources"] if src["id"].startswith("nmt")]
    assert terrain and all(
        src["used_for"] == "pogląd ukształtowania terenu w siatce 5 m" for src in terrain
    )


def test_combined_report_passes_all_ids_and_exposes_them(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = "260305_5.0022.271/2", "260305_5.0022.272"
    calls: list[tuple[str, str, tuple[str, ...]]] = []

    def fake(
        parcel_id: str, day: date, crop: str, terrain_mode: str, members: tuple[str, ...]
    ) -> tuple[dict[str, Any], float]:
        calls.append((parcel_id, terrain_mode, members))
        raw = raw_report()
        raw["parcel"]["parcel_ids"] = list(members)
        return raw, 1.0

    monkeypatch.setattr(analysis_runner, "run_report", fake)
    response = client.get(
        "/api/report",
        params=[("parcel_id", "combined"), ("parcel_ids", second), ("parcel_ids", first)],
    )
    assert response.status_code == 200, response.text
    assert calls == [(first, "overview", (first, second))]
    assert response.json()["parcel"]["parcel_ids"] == [first, second]
    assert any("połączony obszar" in item for item in response.json()["limitations"])


@pytest.mark.parametrize(
    "members",
    [
        ["260305_5.0022.271/2"],
        ["260305_5.0022.271/2", "260305_5.0022.271/2"],
        [],
        ["260305_5.0022.271/2", "niepoprawny"],
        ["260305_5.0022.271/2", *[f"260305_5.0022.{i}" for i in range(10)]],
    ],
)
def test_combined_report_rejects_invalid_selections(client: TestClient, members: list[str]) -> None:
    response = client.get(
        "/api/report",
        params=[("parcel_id", "combined"), *[("parcel_ids", x) for x in members]],
    )
    assert response.status_code == 422


def test_report_rejects_group_parameters_with_single_parcel_id(client: TestClient) -> None:
    first, second = "260305_5.0022.271/2", "260305_5.0022.272"
    response = client.get(
        "/api/report",
        params=[("parcel_id", first), ("parcel_ids", first), ("parcel_ids", second)],
    )
    assert response.status_code == 422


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
    monkeypatch.setattr(uldk, "_egib_point", lambda *args, **kwargs: None)
    monkeypatch.setattr(uldk, "_fetch", lambda params: ["-1 brak wyników"])
    response = client.get("/api/parcels/at", params={"lon": 20.0, "lat": 50.0})
    assert response.status_code == 404

    def down(params: dict[str, str]) -> list[str]:
        raise uldk.UldkError("timeout")

    monkeypatch.setattr(uldk, "_fetch", down)
    response = client.get("/api/parcels/at", params={"lon": 20.0, "lat": 50.0})
    assert response.status_code == 502
    assert "GUGiK" in response.json()["detail"]


def _egib_feature(parcel: uldk.Parcel) -> dict[str, Any]:
    return {
        "type": "Feature",
        "properties": {
            "ID_DZIALKI": parcel.id,
            "NUMER_DZIALKI": parcel.number,
            "NAZWA_GMINY": parcel.commune,
            "NAZWA_OBREBU": parcel.precinct,
        },
        "geometry": parcel.geometry(),
    }


@pytest.mark.parametrize("by_point", [True, False])
def test_exact_parcel_lookup_survives_uldks_outage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, by_point: bool
) -> None:
    requests: list[str] = []
    deadlines: list[float] = []
    parcel = uldk._parse_row(ROW)

    def fetch(
        params: Mapping[str, str],
        *,
        deadline: float | None = None,
        endpoint: str = uldk_transport.URL,
    ) -> str:
        assert deadline is not None
        deadlines.append(deadline)
        if endpoint == uldk_transport.EGIB_WFS_URL:
            requests.append("WFS")
            if by_point:
                assert "BBOX" in params
            else:
                assert f"<fes:Literal>{parcel.id}</fes:Literal>" in params["FILTER"]
            return json.dumps({"type": "FeatureCollection", "features": [_egib_feature(parcel)]})
        requests.append(params["request"])
        raise uldk.UldkError("incident redirect", 503)

    monkeypatch.setattr(uldk_transport, "fetch", fetch)
    path = "/api/parcels/at" if by_point else "/api/parcels/search"
    query = {"lon": 20.0006, "lat": 50.0004} if by_point else {"q": parcel.id}
    response = client.get(path, params=query)
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == parcel.id and body["geometry"] == parcel.geometry()
    assert body["commune"] == parcel.commune and body["county"] == ""
    assert requests == ["GetParcelByXY" if by_point else "GetParcelById", "WFS"]
    assert deadlines[1] - deadlines[0] == pytest.approx(4.0)


@pytest.mark.parametrize("by_point", [True, False])
@pytest.mark.parametrize("valid", [True, False])
def test_lpis_after_cadastral_no_match(
    monkeypatch: pytest.MonkeyPatch, by_point: bool, valid: bool
) -> None:
    parcel = uldk._parse_row(ROW)
    # Web Mercator coordinates around (20 E, 50 N).
    ring = [
        [2226389, 6446275],
        [2226545, 6446275],
        [2226545, 6446430],
        [2226389, 6446430],
        [2226389, 6446275],
    ]
    if by_point and not valid:
        ring = [[x + 500, y] for x, y in ring]
    feature = {
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "properties": {"id_dz_ref": parcel.id if valid else "260305_5.0022.272"},
    }

    def fetch(
        params: Mapping[str, str], *, deadline: float, endpoint: str = uldk_transport.URL
    ) -> str:
        if endpoint == uldk_transport.URL:
            return "-1 brak wyników"
        if endpoint == uldk_transport.EGIB_WFS_URL:
            return '{"type":"FeatureCollection","features":[]}'
        assert endpoint == uldk_transport.LPIS_WFS_URL
        assert params["TYPENAMES"] == "lpis_public:dzialki_referencyjne"
        return json.dumps(
            {
                "type": "FeatureCollection",
                "features": [feature],
                "crs": {"properties": {"name": "urn:ogc:def:crs:EPSG::3857"}},
            }
        )

    monkeypatch.setattr(uldk_transport, "fetch", fetch)
    found = uldk.at_point(20.0006, 50.0004) if by_point else uldk.by_id(parcel.id)
    if valid:
        assert found and found.id == parcel.id and found.source_url == uldk_transport.LPIS_WFS_URL
    else:
        assert found is None


@pytest.mark.parametrize("failure", ["missing", "wrong ID", "bad CRS", "truncated", "hole"])
def test_egib_cannot_claim_an_unverified_parcel(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    parcel = uldk._parse_row(ROW)
    feature = _egib_feature(parcel)
    payload: dict[str, Any] = {"type": "FeatureCollection", "features": [feature]}
    if failure == "missing":
        payload["features"] = []
    elif failure == "wrong ID":
        feature["properties"]["ID_DZIALKI"] = "260305_5.0022.272"
    elif failure == "bad CRS":
        payload["crs"] = {"properties": {"name": "EPSG:3857"}}
    elif failure == "truncated":
        payload["numberMatched"] = 5
    else:
        feature["geometry"]["coordinates"].append(
            [
                [20.0005, 50.0003],
                [20.0007, 50.0003],
                [20.0007, 50.0005],
                [20.0005, 50.0005],
                [20.0005, 50.0003],
            ]
        )

    def fetch(
        params: Mapping[str, str],
        *,
        deadline: float | None = None,
        endpoint: str = uldk_transport.URL,
    ) -> str:
        if endpoint == uldk_transport.EGIB_WFS_URL:
            return json.dumps(payload)
        raise uldk.UldkError("incident redirect", 503)

    monkeypatch.setattr(uldk_transport, "fetch", fetch)
    if failure == "hole":
        response = client.get("/api/parcels/at", params={"lon": 20.0006, "lat": 50.0004})
    else:
        response = client.get("/api/parcels/search", params={"q": parcel.id})
    assert response.status_code == 503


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
    runs: list[tuple[str, date, str, str]] = []

    def fake_run(
        parcel_id: str, day: date, crop: str, progress: Path, terrain_mode: str
    ) -> tuple[dict[str, Any], float]:
        runs.append((parcel_id, day, crop, terrain_mode))
        return {"ok": True}, 1.0

    monkeypatch.setattr(analysis_runner, "_run", fake_run)
    day = date(2026, 6, 1)
    assert analysis_runner.run_report("a", day, "maize") == ({"ok": True}, 1.0)
    analysis_runner.run_report("a", day, "maize")
    analysis_runner.run_report("a", day, "potato")
    analysis_runner.run_report("a", day + timedelta(days=1), "maize")
    analysis_runner.run_report("a", day, "maize", "overview")
    assert runs == [
        ("a", day, "maize", "native"),
        ("a", day, "potato", "native"),
        ("a", day + timedelta(days=1), "maize", "native"),
        ("a", day, "maize", "overview"),
    ]
    analysis_runner.clear_cache()


def test_pending_report_returns_terrain_with_no_recommendations(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = raw_report(water={"status": "unavailable", "reason": "processing", "seasons": []})
    monkeypatch.setattr(
        analysis_runner,
        "run_report",
        lambda *_: analysis_runner.PendingAnalysis(raw, 30.0),
    )

    response = client.get("/api/report", params={"parcel_id": "260305_5.0022.271/2"})

    assert response.status_code == 202
    assert response.headers["Retry-After"] == "3"
    pending = response.json()
    assert pending["status"] == "processing"
    assert pending["retry_after_seconds"] == 3
    report = pending["partial_report"]
    assert report["water"]["assessment_unavailable_reason"] == (
        "Bilans wody jeszcze się liczy. Pokazujemy dostępne dane o terenie."
    )
    assert report["actions"] == []
    assert any(layer["id"] == "parcel" for layer in report["layers"])
    assert any(layer["id"] == "flow" for layer in report["layers"])
    assert report["findings"]


def test_pending_without_a_completed_stage_and_timeout_are_typed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        analysis_runner, "run_report", lambda *_: analysis_runner.PendingAnalysis(None, 30.0)
    )
    pending = client.get("/api/report", params={"parcel_id": "260305_5.0022.271/2"})
    assert pending.status_code == 202
    assert pending.json()["partial_report"] is None

    def timeout(*_: object) -> None:
        raise analysis_runner.AnalysisError(504, "Przekroczono limit czasu.")

    monkeypatch.setattr(analysis_runner, "run_report", timeout)
    failed = client.get("/api/report", params={"parcel_id": "260305_5.0022.271/2"})
    assert failed.status_code == 504
    assert failed.json() == {"detail": "Przekroczono limit czasu."}

    responses = app.openapi()["paths"]["/api/report"]["get"]["responses"]
    for code, model in (("202", "ReportPending"), ("504", "ApiError")):
        schema = responses[code]["content"]["application/json"]["schema"]
        assert schema == {"$ref": f"#/components/schemas/{model}"}


def test_report_documents_both_validation_responses_without_starting_model(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected(*_: object) -> None:
        raise AssertionError("invalid requests must not launch the model")

    monkeypatch.setattr(analysis_runner, "run_report", unexpected)
    bad_id = client.get("/api/report", params={"parcel_id": "Zakrzów 271/2"})
    assert bad_id.status_code == 422
    assert bad_id.json() == {"detail": "Podaj pełny identyfikator działki."}

    bad_crop = client.get(
        "/api/report", params={"parcel_id": "260305_5.0022.271/2", "crop": "unknown-crop"}
    )
    assert bad_crop.status_code == 422
    assert bad_crop.json()["detail"][0]["loc"] == ["query", "crop"]

    response = app.openapi()["paths"]["/api/report"]["get"]["responses"]["422"]
    assert response["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ReportValidationError"
    }
