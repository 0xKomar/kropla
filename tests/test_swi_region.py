import sqlite3
from datetime import date
from pathlib import Path

import h5py
import numpy as np
import pytest

from dzialki import swi_region, swi_source
from prepare_swi import initialize, persist

CELL = (3696, 2115)
LOCATION = (22.002312, 53.113360)


def batch(day, readings, version="1.0.3"):
    return {
        "day": day, "collection": "swi_europe_1km_daily_v1", "version": version,
        "source_url": f"https://example.test/{day}", "etag": '"abc"',
        "network_bytes": 10, "source_bytes": 100,
        "observations": [(*CELL, *readings)],
    }


def test_latest_uses_quality_date_cell_and_same_version_trend(tmp_path):
    cache = tmp_path / "regional.sqlite3"
    with sqlite3.connect(cache) as store:
        initialize(store)
        store.execute("INSERT INTO cells VALUES (?, ?)", CELL)
        for day, values, version in (
            ("2024-07-10", (21, 30, 70, 80, 1), "1.0.2"),
            ("2024-07-13", (25, 31, 45, 53, 1), "1.0.3"),
            ("2024-07-16", (38, 42, 44.5, 76, 1), "1.0.3"),
            ("2024-07-17", (51, 60, 99, 99, 2), "1.0.3"),
            ("2024-07-18", (80, 81, 99, 99, 1), "1.0.3"),
        ):
            store.commit()
            persist(store, batch(day, values, version), {CELL})
    result = swi_region.latest(*LOCATION, date(2024, 7, 17), cache)
    assert result["status"] == "available"
    assert result["observed_date"] == "2024-07-16"
    assert result["swi010"] is None
    assert result["swi020"] == 42
    assert result["qflag010"] == 44.5
    assert result["ssf"] == 1
    assert result["source_url"] == "https://example.test/2024-07-16"
    assert result["cell"] == swi_region.grid_cell(*CELL)
    assert [row["observed_date"] for row in result["recent"]] == ["2024-07-13", "2024-07-16"]
    assert swi_region.latest(*LOCATION, date(2024, 7, 26), cache)["reason"] == "no_qualified_observation"
    assert swi_region.latest(22.5, 53.5, date(2024, 7, 17), cache)["reason"] == "outside_coverage"


def test_absent_and_invalid_caches_are_explicit(tmp_path, monkeypatch):
    monkeypatch.delenv(swi_region.CACHE_ENV, raising=False)
    day = date(2024, 7, 18)
    assert swi_region.latest(*LOCATION, day)["reason"] == "unconfigured"
    missing = tmp_path / "missing.sqlite3"
    assert swi_region.latest(*LOCATION, day, missing)["reason"] == "cache_unavailable"
    assert not missing.exists()
    missing.write_text("invalid SQLite file")
    assert swi_region.latest(*LOCATION, day, missing)["reason"] == "cache_unavailable"


def test_atomic_idempotent_batch_rejects_mixed_revisions(tmp_path):
    with sqlite3.connect(tmp_path / "store.sqlite3") as store:
        initialize(store)
        original = batch("2024-07-17", (10, 20, 90, 90, 1))
        checksum = persist(store, original, {CELL})
        assert persist(store, original, {CELL}) == checksum
        with pytest.raises(ValueError, match="Different SWI source revision"):
            persist(store, original | {"version": "1.0.2"}, {CELL})
        with pytest.raises(ValueError, match="does not match"):
            persist(store, original, {CELL, (1, 1)})
        assert store.execute("SELECT count(*) FROM batches").fetchone() == (1,)
        assert store.execute("SELECT version FROM observations").fetchone() == ("1.0.3",)


def test_batch_reader_groups_cells_in_native_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr(swi_source, "WIDTH", 8)
    monkeypatch.setattr(swi_source, "HEIGHT", 8)
    path = tmp_path / "source.nc"
    cells = {(5, 5), (6, 5), (7, 6), (2, 2), (1, 3)}

    class LocalRanges:
        calls = 0

        def fetch(self, start, length):
            self.calls += 1
            with Path(path).open("rb") as stream:
                stream.seek(start)
                return stream.read(length)

    expected = np.arange(64, dtype=np.uint8).reshape(1, 8, 8)
    with h5py.File(path, "w") as store:
        store.create_dataset("SWI_010", data=expected, chunks=(1, 4, 4), compression="gzip", shuffle=True)
    reader = LocalRanges()
    with h5py.File(path) as store:
        values = swi_source._read_variable(store["SWI_010"], cells, reader, full=False)
        assert values == swi_source._read_variable(store["SWI_010"], cells, reader, full=True)
    assert values == {(x, y): expected[0, y, x] for x, y in cells}
    assert reader.calls == 2
