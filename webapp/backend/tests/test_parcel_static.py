import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kowr_api import parcel_index, parcel_static, uldk
from kowr_api.main import app
from kowr_api.parcel_wfs import URL
from kowr_api.prepare_egib_packs import generate
from kowr_api.prepare_parcels import build

PARCEL = "120101_1.0001.1/4"
AMBIGUOUS = "120101_1.0001.2"
UNKNOWN = "120101_1.0001.3"


def row(id_: str, wkt: str) -> str:
    return f"{id_}|województwo|powiat|gmina|obręb|1|SRID=4326;{wkt}"


@pytest.fixture
def fixture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path]:
    index = tmp_path / "source.sqlite3"
    build(
        [
            row(PARCEL, "POLYGON((20.247 50,20.254 50,20.254 50.007,20.247 50.007,20.247 50))"),
            row(
                AMBIGUOUS,
                "POLYGON((20.25 50.01,20.259 50.01,20.259 50.012,20.25 50.012,20.25 50.01))",
            ),
            row(UNKNOWN, "POLYGON((20.6 50,20.61 50,20.61 50.01,20.6 50.01,20.6 50))"),
        ],
        index,
        source_url=URL,
    )
    with sqlite3.connect(index) as db:
        db.executescript(
            "ALTER TABLE parcels RENAME TO initial; "
            "CREATE TABLE parcels (id TEXT NOT NULL, source_row TEXT NOT NULL); "
            "INSERT INTO parcels SELECT * FROM initial; DROP TABLE initial;"
        )
        db.execute(
            "UPDATE parcels SET id=?, source_row=replace(source_row, ?, ?) WHERE id=?",
            (AMBIGUOUS, UNKNOWN, AMBIGUOUS, UNKNOWN),
        )
    monkeypatch.delenv(parcel_index.ENV, raising=False)
    monkeypatch.delenv(parcel_static.ENV, raising=False)
    monkeypatch.setenv(parcel_static.ROOT_ENV, str(tmp_path))
    edition = tmp_path / "egib"
    generate(index, edition, "fixture", {(2024, 5000), (2025, 5000), (2025, 5001)})
    return index, edition


def test_cell_and_partition_seams_match_local_parcel_reader(
    fixture: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    index, _ = fixture
    points = [(20.249, 50.002), (20.25, 50.002), (20.251, 50.002), (20.254, 50.002)]
    monkeypatch.setenv(parcel_index.ENV, str(index))
    expected = [parcel_index.at_point(*p) for p in points]
    parcel = parcel_index.by_id(PARCEL)
    assert expected == [parcel, parcel, parcel, None]
    monkeypatch.delenv(parcel_index.ENV)
    assert [parcel_index.at_point(*p) for p in points] == expected
    assert parcel_index.by_id(PARCEL) == parcel
    assert parcel_index.by_id(AMBIGUOUS) is None
    assert parcel_index.by_id(UNKNOWN) is None
    assert parcel_index.at_point(21.1, 50.1) is None


def test_api_uses_static_egib_and_declines_corrupt_file(
    fixture: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, files = fixture
    calls: list[str] = []

    def live(params: dict[str, str]) -> list[str]:
        calls.append(params["request"])
        return ["-1"]

    monkeypatch.setattr(uldk, "_fetch", live)
    monkeypatch.setattr(uldk, "_egib_parcels", lambda *args, **kwargs: [])
    client = TestClient(app)
    search = client.get("/api/parcels/search", params={"q": PARCEL})
    point = client.get("/api/parcels/at", params={"lon": 20.25, "lat": 50.002})
    assert search.status_code == point.status_code == 200
    assert search.json() == point.json()
    assert not calls
    keys = parcel_static.id_key(PARCEL)
    assert keys is not None
    group, key = keys
    path = files / "groups" / group / f"{key}.json.gz"
    path.write_bytes(path.read_bytes() + b"invalid")
    assert client.get("/api/parcels/search", params={"q": PARCEL}).status_code == 404
    assert calls == ["GetParcelById"]
