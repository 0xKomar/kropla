import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from kowr_api.demo import GeoJsonPoint, GeoJsonPolygon
from kowr_api.main import app


def test_demo_report_labels_archived_evidence_and_scenarios() -> None:
    with TestClient(app) as client:
        response = client.get("/api/demo/report")

    assert response.status_code == 200
    report = response.json()
    assert report["mode"] == "demo"
    assert report["water_deficit_status"] == "unavailable"

    parcel = report["parcel"]
    assert parcel["id"] == "260305_5.0022.271/2"
    assert parcel["municipality"] == "Skalbmierz"
    assert parcel["cadastral_district"] == "Zakrzów"
    assert parcel["area_ha"] == 0.992
    ring = parcel["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1]
    assert all(20 < lon < 21 and 50 < lat < 51 for lon, lat in ring)

    terrain = report["terrain"]
    assert terrain["evidence_type"] == "modeled"
    assert terrain["source"]["survey_date"] == "2023-05-09"
    assert [item["rainfall_mm"] for item in terrain["storm_runoff"]] == [20, 35, 50]
    assert [item["runoff_mm"] for item in terrain["storm_runoff"]] == [0.4, 4.6, 11.9]

    candidates = terrain["candidates"]
    assert [candidate["id"] for candidate in candidates] == ["P1", "P2", "P3"]
    assert [candidate["geometry"]["coordinates"] for candidate in candidates] == [
        [20.3870822, 50.299157],
        [20.3871292, 50.30029],
        [20.3879143, 50.299273],
    ]
    assert all(candidate["relationship_to_parcel"] == "outside" for candidate in candidates)
    assert candidates[0]["storm_runoff"][1] == {"rainfall_mm": 35, "runoff_m3": 690.8}


def test_demo_partial_report_exposes_available_and_missing_evidence() -> None:
    with TestClient(app) as client:
        legacy = client.get("/api/demo/report")
        partial = client.get("/api/demo/partial-report")

    assert legacy.status_code == partial.status_code == 200
    report = partial.json()
    assert report.pop("evidence") == {
        "terrain": {"status": "available", "evidence_type": "modeled"},
        "water_deficit": {
            "status": "unavailable",
            "reason": (
                "Ten przykład zawiera archiwalny model terenu. "
                "Brakuje danych o uprawie oraz danych do oceny bieżącego "
                "i wieloletniego niedoboru wody."
            ),
        },
        "recommendations": {
            "status": "not_generated",
            "reason": "Zalecenia wymagają oceny niedoboru wody, której brakuje w tym przykładzie.",
        },
    }
    assert report == legacy.json()
    assert "evidence" not in legacy.json()

    schema = app.openapi()
    operations = schema["paths"]
    assert operations["/api/demo/report"]["get"]["responses"]["200"]["content"]["application/json"][
        "schema"
    ] == {"$ref": "#/components/schemas/DemoReport"}
    assert operations["/api/demo/partial-report"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"] == {"$ref": "#/components/schemas/DemoPartialReport"}
    models = schema["components"]["schemas"]
    assert models["DemoReport"]["additionalProperties"] is False
    assert "evidence" not in models["DemoReport"]["properties"]
    assert "evidence" in models["DemoPartialReport"]["required"]


@pytest.mark.parametrize("path", ["/api/demo/report", "/api/demo/partial-report"])
def test_demo_report_rejects_other_parcels(path: str) -> None:
    with TestClient(app) as client:
        response = client.get(path, params={"parcel_id": "300106_5.0002.6/1"})

    assert response.status_code == 404
    assert response.json() == {"detail": "Ta działka nie jest dostępna w demonstracji."}

    operation = app.openapi()["paths"][path]["get"]
    error_schema = operation["responses"]["404"]["content"]["application/json"]["schema"]
    assert error_schema == {"$ref": "#/components/schemas/DemoReportNotFound"}


def test_geojson_polygon_rejects_open_ring() -> None:
    with pytest.raises(ValidationError, match="GeoJSON rings must be closed"):
        GeoJsonPolygon.model_validate_json(
            '{"type":"Polygon","coordinates":[[[20,50],[21,50],[21,51],[20,51]]]}'
        )


def test_geojson_point_rejects_coordinates_outside_wgs84() -> None:
    with pytest.raises(ValidationError):
        GeoJsonPoint.model_validate_json('{"type":"Point","coordinates":[20,2180]}')
