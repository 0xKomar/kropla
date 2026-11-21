import json
import sqlite3
from datetime import date

import pytest
from shapely.geometry import LineString, box

from dzialki import bdot, bdot_index, bdot_packs
from parcel_report import sources_used
from prepare_bdot_packs import generate


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    monkeypatch.delenv(bdot.PREPARED_ENV, raising=False)
    road = LineString([(4950, 2500), (5050, 2500)])
    attrs = {"SZER_NAWIE": 14, "POCZ_WERSJ": "2024-07-18"}
    index = tmp_path / "bdot.sqlite3"
    with sqlite3.connect(index) as db:
        db.executescript(bdot_index.SCHEMA)
        db.execute(f"PRAGMA user_version = {bdot_index.SCHEMA_VERSION}")
        db.executemany(
            "INSERT INTO classes VALUES (?, 0)", ((code,) for code in bdot.LAYERS)
        )
        db.execute(
            "INSERT INTO features VALUES (1, 'SKDR_L', ?, ?)",
            (road.wkb, json.dumps(attrs)),
        )
        db.execute("INSERT INTO bounds VALUES (1, 4950, 5050, 2500, 2500)")
    packs = tmp_path / "pack-v1"
    manifest = generate(index, packs, "pack-v1", [(0, 0), (1, 0), (2, 0)], 10_000)
    monkeypatch.setenv(bdot.PACKS_ENV, str(packs))
    return index, packs, manifest


def test_static_tiles_preserve_full_geometry_at_seams_and_index_precedence(
    prepared, monkeypatch
):
    index, packs, manifest = prepared
    assert manifest["tiles"]["0_0"]["features"] == 1
    assert manifest["tiles"]["1_0"]["features"] == 1
    window = box(4990, 2490, 5010, 2510)
    [static] = bdot.load("9999", window)
    assert static["geom"].bounds == (4950.0, 2500.0, 5050.0, 2500.0)
    for end_at in [5000, 5001]:
        window_ending_at_seam = box(4950, 2490, end_at, 2510)
        assert len(bdot.load("9999", window_ending_at_seam)) == 1
    (packs / "tiles/1_0.json.gz").unlink()
    monkeypatch.setenv(bdot.PREPARED_ENV, str(index))
    assert bdot.load("9999", window) == [static]


def test_static_tiles_distinguish_empty_missing_and_corrupt(prepared):
    _, packs, _ = prepared
    assert bdot.load("9999", box(11000, 2000, 11100, 2100)) == []
    with pytest.raises(bdot_index.PreparedBdotUnavailable, match="cover 3_0"):
        bdot.load("9999", box(15000, 2000, 15100, 2100))
    tile = packs / "tiles/0_0.json.gz"
    blob = tile.read_bytes()
    tile.write_bytes(bytes([blob[0] ^ 1]) + blob[1:])
    with pytest.raises(bdot_index.PreparedBdotUnavailable, match="checksum"):
        bdot.load("9999", box(4800, 2400, 5000, 2600))


def test_static_tile_report_source_is_national(prepared, monkeypatch):
    def report_bdot():
        return next(
            s
            for s in sources_used(
                {"id": "9999"}, {"dem_meta": {}}, {}, {}, None, date(2026, 11, 21)
            )
            if s["id"] == "bdot10k"
        )

    packed = report_bdot()
    assert "pakietach" in packed["name"]
    assert packed["url"] == bdot_packs.SOURCE_URL
    monkeypatch.delenv(bdot.PACKS_ENV)
    assert report_bdot()["name"] == "BDOT10k, powiat 9999"


def test_partition_build_resumes_and_verifies_cross_partition_windows(
    prepared, monkeypatch, tmp_path, capsys
):
    import prepare_bdot_country_packs as country

    index, _, _ = prepared
    with sqlite3.connect(index) as db:
        db.execute("INSERT INTO metadata VALUES ('snapshot', '{}')")
    border = tmp_path / "prg.geojson"
    border.write_text("{}")
    monkeypatch.setattr(
        country,
        "nationwide_cells",
        lambda _: ({"0_0": [(9, 0)], "1_0": [(10, 0)]}, "v1"),
    )
    output = tmp_path / "country"
    partial = tmp_path / ".country.partial" / "partitions" / "0_0"
    generate(index, partial, "v1", [(9, 0)], 10_000)
    country.build(index, output, "v1", border, jobs=1, max_bytes=100_000, reserve=0)
    output_lines = capsys.readouterr().out.splitlines()
    assert json.loads(output_lines[0])["resumed_partitions"] == 1
    assert (output / "manifest.json").exists()
    assert not partial.exists()
    monkeypatch.setenv(bdot.PACKS_ENV, str(output))
    window = box(49990, 2400, 50010, 2600)
    assert bdot.load("9999", window) == []
    sub_manifest = output / "partitions" / "1_0" / "manifest.json"
    sub_manifest.write_bytes(sub_manifest.read_bytes() + b" ")
    with pytest.raises(
        bdot_index.PreparedBdotUnavailable, match="manifest failed checksum"
    ):
        bdot.load("9999", window)
