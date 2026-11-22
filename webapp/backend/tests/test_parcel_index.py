from pathlib import Path

import pytest

from kowr_api import parcel_index
from kowr_api.parcel_wfs import URL, Region, fetch
from kowr_api.prepare_parcels import build


def source(parcels_id: str, wkt: str) -> str:
    return f"{parcels_id}|mazowieckie|powiat|gmina|obręb|1|SRID=4326;{wkt}"


def test_lookup_interior_holes_disconnected_parts_and_shared_boundaries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "test.sqlite"
    row = source(
        "120101_1.0001.1",
        "MULTIPOLYGON(((20 50,21 50,21 51,20 51,20 50),"
        "(20.2 50.2,20.4 50.2,20.4 50.4,20.2 50.4,20.2 50.2)),"
        "((22 50,23 50,23 51,22 51,22 50)))",
    )
    adjacent = source("120101_1.0001.2", "POLYGON((21 50,22 50,22 51,21 51,21 50))")
    build([row, adjacent], db, source_url=URL)
    monkeypatch.setenv(parcel_index.ENV, str(db))
    parcel = parcel_index.by_id("120101_1.0001.1")
    assert parcel is not None and parcel.id == "120101_1.0001.1"
    assert parcel.source_url == URL
    assert parcel_index.at_point(20.1, 50.1) == parcel
    assert parcel_index.at_point(22.5, 50.5) == parcel
    assert parcel_index.at_point(20.3, 50.3) is None
    assert parcel_index.at_point(20.2, 50.3) is None
    assert parcel_index.at_point(21.0, 50.5) is None
    assert parcel_index.at_point(24.0, 50.5) is None
    assert parcel_index.by_id("120101_1.0001.313") is None


def test_malformed_refresh_keeps_prior_index_and_unreadable_lookup_falls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "parcel file.sqlite"
    row = source("120101_1.0001.2", "POLYGON((21 50,22 50,22 51,21 51,21 50))")
    build([row], db)
    with pytest.raises(ValueError, match="EPSG:4326"):
        build([row.replace("SRID=4326", "SRID=2180")], db)
    monkeypatch.setenv(parcel_index.ENV, str(db))
    assert parcel_index.by_id("120101_1.0001.2") is not None
    db.write_bytes(b"invalid file")
    assert parcel_index.by_id("120101_1.0001.2") is None
    assert parcel_index.at_point(21.1, 50.1) is None


def test_integrated_egib_response_provides_geometry_and_correct_region_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def feature(code: str) -> dict[str, object]:
        return {
            "properties": {
                "ID_DZIALKI": code,
                "NAZWA_OBREBU": "CZAPLICE",
                "NAZWA_GMINY": "Łomża",
                "NUMER_DZIALKI": "118",
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[20, 50], [21, 50], [21, 51], [20, 51], [20, 50]]],
            },
        }

    region = Region(698000, 580000, 703000, 595000, "2007", "łomżyński", "podlaskie")
    calls: list[int] = []

    def page(current: Region, start: int) -> list[dict[str, object]]:
        assert current == region
        calls.append(start)
        return {
            0: [feature("200702_2.0006.118"), feature("200801_1.0006.118")],
            2: [],
        }[start]

    monkeypatch.setattr("kowr_api.parcel_wfs._page", page)
    monkeypatch.setattr("kowr_api.parcel_wfs.PAGE_SIZE", 2)
    rows = fetch([region])
    assert calls == [0, 2]
    assert len(rows) == 1
    assert rows[0].startswith("200702_2.0006.118|podlaskie|łomżyński|Łomża|CZAPLICE|118|")


def test_existing_http_seams_use_prepared_positive_and_fall_back_on_miss(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi.testclient import TestClient

    from kowr_api import uldk
    from kowr_api.main import app

    row = source("120101_1.0001.2", "POLYGON((21 50,22 50,22 51,21 51,21 50))")
    db = tmp_path / "http.sqlite"
    build([row], db)
    monkeypatch.setenv(parcel_index.ENV, str(db))
    calls: list[str] = []

    def live(params: dict[str, str]) -> list[str]:
        calls.append(params["request"])
        return ["-1"]

    monkeypatch.setattr(uldk, "_fetch", live)
    monkeypatch.setattr(uldk, "_egib_parcels", lambda *args, **kwargs: [])
    client = TestClient(app)
    search = client.get("/api/parcels/search", params={"q": "120101_1.0001.2"})
    point = client.get("/api/parcels/at", params={"lon": 21.1, "lat": 50.1})
    assert search.status_code == point.status_code == 200
    assert search.json() == point.json()
    assert not calls
    assert client.get("/api/parcels/at", params={"lon": 21, "lat": 50.1}).status_code == 404
    assert client.get("/api/parcels/search", params={"q": "120101_1.0001.3"}).status_code == 404
    assert calls == ["GetParcelByXY", "GetParcelById"]
