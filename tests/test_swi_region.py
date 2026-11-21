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


def test_revision_2_new_epoch_and_categorical_ssf(tmp_path, monkeypatch):
    day = date(2026, 11, 20)
    url = f"{swi_source.MIRROR}/c_gls_SWI1km_202611201200_CEURO_SCATSAR_V2.1.1.nc"
    path = tmp_path / "source.nc"
    monkeypatch.setattr(swi_source, "WIDTH", 5)
    monkeypatch.setattr(swi_source, "HEIGHT", 1)
    with h5py.File(path, "w") as store:
        time = store.create_dataset("time", data=[0])
        time.attrs["units"] = np.bytes_("days since 2026-11-20 12:00:00")
        time.attrs["calendar"] = np.bytes_("proleptic_gregorian")
        store.create_dataset("lon", data=[swi_region.grid_cell(col, 0)["longitude"] for col in range(5)])
        store.create_dataset("lat", data=[swi_region.grid_cell(0, 0)["latitude"]])
        for name, readings in zip(swi_source.VARIABLES, (
            [90, 91, 92, 93, 254], [106, 120, 121, 122, 255],
            [90, 89, 98, 99, 254], [105, 106, 199, 202, 255], [2, 4, 6, 0, 254],
        )):
            band = store.create_dataset(name, data=np.array([[readings]], dtype=np.uint8))
            band.attrs["_FillValue"] = 255
            band.attrs["scale_factor"] = 0.5
        store["SSF"].attrs["flag_values"] = [0, 1, 2, 3, 255]

    class LocalAsset:
        etag = '"local-v2"'
        bytes = 0
        requests = 0
        length = path.stat().st_size

        def __init__(self, requested_url):
            assert requested_url == url

        def __enter__(self):
            self.stream = path.open("rb")
            self.stream.etag = self.etag
            self.stream.bytes = self.bytes
            self.stream.requests = self.requests
            self.stream.length = self.length
            return self.stream

        def __exit__(self, *_):
            self.stream.close()

    monkeypatch.setattr(swi_source, "RangeReader", LocalAsset)
    cells = {(col, 0) for col in range(5)}
    extracted = swi_source.fetch_cells(day, cells, url, full=True)
    assert extracted["version"] == "2.1.1"
    assert [row[-1] for row in extracted["observations"]] == [1, 2, 3, 0, None]
    assert extracted["observations"][0] == (0, 0, 45.0, 53.0, 45.0, 52.5, 1)
    assert extracted["observations"][-1] == (4, 0, None, None, None, None, None)
    cache = tmp_path / "cache.sqlite3"
    with sqlite3.connect(cache) as store:
        initialize(store)
        store.executemany("INSERT INTO cells VALUES (?, ?)", sorted(cells))
        store.commit()
        persist(store, extracted, cells)
    qualified = swi_region.latest(-10.9955, 71.9955, day, cache)
    assert qualified["observed_date"] == "2026-11-20"
    assert qualified["swi010"] == 45.0 and qualified["swi020"] is None
    assert swi_region.latest(-10.987, 71.9955, day, cache)["reason"] == "no_qualified_observation"
    with h5py.File(path, "r+") as store:
        store["time"][0] = 1
    with pytest.raises(swi_source.SourceError, match="does not match"):
        swi_source.fetch_cells(day, cells, url, full=True)


def test_corrected_v2_asset_is_used_when_catalogue_lags(monkeypatch):
    class Catalogue:
        def raise_for_status(self):
            pass

        def json(self):
            return {"features": [{"id": "c_gls_SWI1km_202611201200_CEURO_SCATSAR_V2.0.1_nc"}]}

    monkeypatch.setattr(swi_source.requests, "get", lambda *args, **kwargs: Catalogue())
    url = swi_source.catalogue_asset(date(2026, 11, 20))
    assert url.endswith("202611201200_CEURO_SCATSAR_V2.1.1.nc")


def test_static_window_matches_sqlite_without_future_or_frozen_values(tmp_path, monkeypatch):
    from dzialki import swi_static
    from prepare_swi_static import publish

    cache = tmp_path / "swi.sqlite3"
    static = tmp_path / "swi-v1"
    with sqlite3.connect(cache) as store:
        initialize(store)
        store.executemany("INSERT INTO cells VALUES (?, ?)", [CELL, (CELL[0] + 2, CELL[1])])
        store.commit()
        for day, values in (
            ("2024-07-10", (10, 23, 65, 72, 1)),
            ("2024-07-13", (25, 31, 45, 53, 1)),
            ("2024-07-16", (38, 42, 44.5, 76, 1)),
            ("2024-07-17", (51, 60, 99, 99, 2)),
            ("2024-07-18", (80, 81, 99, 99, 1)),
        ):
            persist(store, batch(day, values), {CELL})
    publish(cache, static)
    monkeypatch.delenv(swi_region.CACHE_ENV, raising=False)
    monkeypatch.setenv(swi_static.ENV, str(static))
    analysis = date(2024, 7, 17)
    result = swi_region.latest(*LOCATION, analysis)
    assert result == swi_region.latest(*LOCATION, analysis, cache)
    assert result["observed_date"] == "2024-07-16"
    check = swi_region.grid_cell(CELL[0] + 1, CELL[1])
    assert swi_region.latest(check["longitude"], check["latitude"], analysis)["reason"] == "outside_coverage"
    assert swi_region.latest(*LOCATION, date(2024, 7, 26))["reason"] == "no_qualified_observation"

    original = static / "window-2024-07-17.bin.gz"
    original.write_bytes(b"not the expected archive")
    assert swi_region.latest(*LOCATION, analysis)["reason"] == "cache_unavailable"
    monkeypatch.setenv(swi_region.CACHE_ENV, str(cache))
    assert swi_region.latest(*LOCATION, analysis) == result
