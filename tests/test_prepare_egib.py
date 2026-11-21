"""Exercise the optional local build and its existing runtime reader."""

import json
import sqlite3
from pathlib import Path

import pytest

pytest.importorskip("pyarrow")

import pyarrow as pa
from pyarrow import parquet
from shapely.geometry import box

from prepare_egib import build


def _write(path: Path, *, crs: int = 2180) -> None:
    ids = ["200702_2.0006.118", "200702_2.0006.119", "invalid", "200702_2.0006.120"]
    geometries = [
        box(700850, 587300, 700890, 587340).wkb,
        box(700950, 587300, 700990, 587340).wkb,
        box(701050, 587300, 701090, 587340).wkb,
        None,
    ]
    table = pa.table({
        "id_dzialki": ids,
        "numer_dzialki": ["118", "119", "NA", "120"],
        "nazwa_obrebu": ["Czaplice"] * 4,
        "nazwa_gminy": ["Łomża"] * 4,
        "geometry": geometries,
    })
    geo = {
        "primary_column": "geometry",
        "columns": {"geometry": {"encoding": "WKB", "crs": {"id": {"authority": "EPSG", "code": crs}}}},
    }
    parquet.write_table(table.replace_schema_metadata({"geo": json.dumps(geo)}), path)


def test_egib_ingestion_counts_invalid_rows_and_never_overwrites_on_bad_crs(tmp_path: Path) -> None:
    source = tmp_path / "source.parquet"
    index = tmp_path / "index.sqlite"
    _write(source)
    info = build(source, index)
    assert info["source_rows"] == 4
    assert info["rows"] == 2
    assert info["invalid_rows_excluded"] == 2
    with sqlite3.connect(index) as db:
        assert db.execute("SELECT count(*) FROM parcel_bounds").fetchone() == (2,)
        assert db.execute("SELECT typeof(source_row) FROM parcels").fetchall() == [("blob",)] * 2
    original = index.read_bytes()
    _write(source, crs=4326)
    with pytest.raises(ValueError, match="EPSG:2180"):
        build(source, index)
    assert index.read_bytes() == original
