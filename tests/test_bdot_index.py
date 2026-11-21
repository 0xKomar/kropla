import json
import sqlite3

import pytest
from pyproj import CRS
from shapely.geometry import LineString, box

from dzialki import bdot, bdot_index


def test_prepared_index_matches_reader_contract_and_keeps_empty_distinct(
    tmp_path, monkeypatch
):
    path = tmp_path / "bdot.sqlite"
    road = LineString([(500000, 500000), (500075, 500075)])
    attributes = {
        "SZER_NAWIE": 14,
        "NAZWA_DROG": "droga sołecka",
        "POCZ_WERSJ": "2024-07-18",
        "KLASA_DROG": "droga lokalna",
    }
    with sqlite3.connect(path) as db:
        db.executescript(bdot_index.SCHEMA)
        db.execute(f"PRAGMA user_version = {bdot_index.SCHEMA_VERSION}")
        db.executemany(
            "INSERT INTO classes VALUES (?, 0)", ((code,) for code in bdot.LAYERS)
        )
        db.execute(
            "INSERT INTO features VALUES (1, 'SKDR_L', ?, ?)",
            (road.wkb, json.dumps(attributes)),
        )
        db.execute("INSERT INTO bounds VALUES (1, 500000, 500075, 500000, 500075)")
    monkeypatch.setenv(bdot.PREPARED_ENV, str(path))
    assert bdot.prepare("9999") == path
    window = box(500020, 500020, 500030, 500030)
    [indexed] = bdot.load("9999", window)
    assert indexed == bdot._feature("SKDR_L", road, attributes, window.buffer(50))
    assert indexed["buffer"] == 11
    assert bdot.load("9999", box(500020, 500040, 500030, 500050)) == []

    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM classes WHERE code='SWKN_L'")
    with pytest.raises(bdot_index.PreparedBdotUnavailable, match="missing"):
        bdot.load("9999", window)


def test_preparation_with_geo_format_and_all_classes(tmp_path, monkeypatch):
    arrow = pytest.importorskip("pyarrow")
    parquet = pytest.importorskip("pyarrow.parquet")
    from prepare_bdot import REQUIRED, build

    shape = LineString([(500000, 500000), (500040, 500040)])
    metadata = {
        "version": "1.1.0",
        "primary_column": "GEOM",
        "columns": {
            "GEOM": {"encoding": "WKB", "crs": CRS.from_epsg(2180).to_json_dict()}
        },
    }
    for code in bdot.LAYERS:
        data = {
            "GEOM": [shape.wkb if code == "SKDR_L" else None],
            "POCZATEKWERSJIOBIEKTU": ["2024-07-18T12:00:00+00:00"],
            "ZRODLODANYCHGEOMETRYCZNYCH": ["EGiB"],
        }
        for field in REQUIRED.get(code, []):
            data[field] = [14 if "SZEROKOSC" in field else "droga sołecka"]
        table = arrow.table(data).replace_schema_metadata(
            {b"geo": json.dumps(metadata).encode()}
        )
        parquet.write_table(table, tmp_path / f"OT_{code}.parquet")
    target = tmp_path / "national.sqlite3"
    result = build(tmp_path, target)
    assert result["classes"]["SKDR_L"]["features"] == 1
    assert result["classes"]["SWKN_L"]["empty"] == 1
    monkeypatch.setenv(bdot.PREPARED_ENV, str(target))
    [road] = bdot.load("1002", box(500010, 500010, 500030, 500030))
    assert (road["name"], road["version"], road["buffer"]) == (
        "droga sołecka",
        "2024-07-18",
        11,
    )
    assert road["attrs"]["źródło danych"] == "EGiB"

    (tmp_path / "OT_SWKN_L.parquet").unlink()
    with pytest.raises(ValueError, match="SWKN_L"):
        build(tmp_path, tmp_path / "partial.sqlite")
    assert not (tmp_path / "partial.sqlite").exists()
