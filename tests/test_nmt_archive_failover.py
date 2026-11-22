import json
from pathlib import Path

import numpy as np
import pytest
import requests
from shapely.geometry import box

from dzialki import terrain
from dzialki.nmt_region import prepare_region
from parcel_report import sources_used


def sheet(year, **overrides):
    return {
        "godlo": "test",
        "year": year,
        "geometry": box(0, 0, 4, 4).__geo_interface__,
        "char_przestrz": "1.00 m",
        "zrodlo_danych": "Skaning laserowy",
        "uklad_xy": "PL-1992",
        "uklad_h": "PL-EVRF2007-NH",
        "url_do_pobrania": f"https://example.test/test-{year}.asc",
    } | overrides


def ascii_grid(rows=4, declared=4, x=0, fill=20):
    return (
        f"ncols 4\nnrows {declared}\nxllcorner {x}\nyllcorner 0\ncellsize 1\nnodata_value -9999\n"
        + f"{fill} {fill} {fill} {fill}\n" * rows
    ).encode()


def test_resolves_same_grid_after_corrupt_native_archive_and_exposes_provenance(tmp_path, monkeypatch):
    primary, older = sheet(2024), sheet(2022)
    previous = sheet(2023, zrodlo_danych="Zdj. lotnicze", blad_sr_wys="0.50")
    attempts = []

    def fetch(url, **_):
        attempts.append(url)
        return ascii_grid(declared=3) if url == primary["url_do_pobrania"] else ascii_grid()

    monkeypatch.setattr(terrain, "RAW", tmp_path)
    monkeypatch.setattr(terrain.sources, "cached_get", fetch)
    chosen = terrain._archive_choices(primary, [older, previous])
    z, _, _, _, meta = terrain._assemble_dem((0, 0, 4, 4), [chosen])
    assert np.all(z == 20)
    assert attempts == [primary["url_do_pobrania"], previous["url_do_pobrania"]]
    used = meta["sheets_info"][0]
    assert used["year"] == 2023
    assert used["url"] == previous["url_do_pobrania"]
    assert used["archive_fallback"] == {
        "reason": "corrupt_native_archive",
        "rejected_year": 2024,
        "rejected_url": primary["url_do_pobrania"],
        "detail": "NMT archive test_2024.asc declares 3 × 4 cells but contains 4 × 4",
    }
    src = sources_used({"id": "302100"}, {"dem_meta": meta}, {}, {}, None, "2024-07-18")[1]
    assert src["data_date"] == "2023"
    assert src["archive_fallback"] == used["archive_fallback"]
    assert src["source"] == "Zdj. lotnicze"
    assert src["vertical_error_m"] == "0.50"
    assert not (tmp_path / "test_2024.npy").exists()


def test_only_two_strictly_older_compatible_footprints_are_eligible():
    primary = sheet(2024)
    choices = terrain._archive_choices(primary, [
        sheet(2025),
        sheet(2023, char_przestrz="5.00 m"),
        sheet(2023, uklad_h="PL-KRON86-NH"),
        sheet(2023, uklad_xy="PL-2000:S6"),
        sheet(2023, geometry=box(0, 0, 3, 3).__geo_interface__),
        sheet(2023), sheet(2022), sheet(2021),
    ])
    assert [candidate["year"] for candidate in choices["archive_alternates"]] == [2023, 2022]


@pytest.mark.parametrize("broken_response", [False, True])
def test_provider_failure_does_not_downgrade(tmp_path, monkeypatch, broken_response):
    primary = terrain._archive_choices(sheet(2024), [sheet(2023)])
    attempts = []

    def fetch(url, **_):
        attempts.append(url)
        if broken_response:
            return b"<html>Service unavailable</html>"
        raise requests.Timeout()

    monkeypatch.setattr(terrain, "RAW", tmp_path)
    monkeypatch.setattr(terrain.sources, "cached_get", fetch)
    with pytest.raises(ValueError if broken_response else requests.Timeout):
        terrain._read_archive_choice(primary)
    assert attempts == [primary["url_do_pobrania"]]


@pytest.mark.parametrize(("offset", "message"), [(0.5, "declares"), (1, "complete analysis window")])
def test_disallows_half_shift_and_incomplete_earlier_window(tmp_path, monkeypatch, offset, message):
    newest, older = sheet(2024), sheet(2023)
    primary = terrain._archive_choices(newest, [older])
    monkeypatch.setattr(terrain, "RAW", tmp_path)
    monkeypatch.setattr(
        terrain.sources, "cached_get",
        lambda url, **_: ascii_grid(declared=3) if url == newest["url_do_pobrania"]
        else ascii_grid(x=offset),
    )
    with pytest.raises(terrain.CorruptNmtArchive, match=message):
        terrain._assemble_dem((0, 0, 4, 4), [primary])


def test_preparation_publishes_the_actual_earlier_grid_and_then_loads_offline(tmp_path, monkeypatch):
    newest, older = sheet(2024), sheet(2023)
    monkeypatch.setattr(
        terrain, "_index_sheets",
        lambda _bounds, year, **_: [item for item in (newest, older) if item["year"] == year],
    )
    attempts = []

    def fetch(url, **_):
        attempts.append(url)
        return ascii_grid(declared=3) if url == newest["url_do_pobrania"] else ascii_grid()

    monkeypatch.setattr(terrain.sources, "cached_get", fetch)
    prepare_region((0, 0, 4, 4), tmp_path)
    manifest = json.loads((Path(tmp_path) / "index.json").read_text())
    assert manifest["sheets"][0]["year"] == 2023
    assert manifest["sheets"][0]["archive_fallback"]["rejected_year"] == 2024
    monkeypatch.setenv("KOWR_NMT_REGION", str(tmp_path))
    z, *_, meta = terrain.load_dem((0, 0, 4, 4), 0)
    assert np.all(z == 20)
    assert meta["sheets_info"][0]["year"] == 2023
    assert attempts == [newest["url_do_pobrania"], older["url_do_pobrania"]]


def test_mismatched_coordinates_are_skipped_before_native_download(tmp_path, monkeypatch):
    native = sheet(2024)
    unsupported = sheet(2025, godlo="zone-six", char_przestrz="0.50 m", uklad_xy="PL-2000:S6")
    other_datum = sheet(2026, godlo="kron86", uklad_h="PL-KRON86-NH")
    by_year = {s["year"]: s for s in (native, unsupported, other_datum)}
    monkeypatch.setattr(terrain, "_index_sheets", lambda _bounds, year, **_: (
        [by_year[year]] if year in by_year else []
    ))
    monkeypatch.setattr(terrain, "RAW", tmp_path)
    seen = []

    def fetch(url, **_):
        seen.append(url)
        return ascii_grid(fill=25)

    monkeypatch.setattr(terrain.sources, "cached_get", fetch)
    grid, *_, meta = terrain.load_dem((0, 0, 4, 4), 0)
    np.testing.assert_array_equal(grid, np.full((4, 4), 25))
    assert seen == [native["url_do_pobrania"]]
    assert meta["sheets_info"][0]["url"] == native["url_do_pobrania"]
    del by_year[native["year"]]
    with pytest.raises(terrain.NmtCoverageUnavailable, match="No compatible"):
        terrain.load_dem((0, 0, 4, 4), 0)
    assert seen == [native["url_do_pobrania"]]


def test_native_nodata_recovers_only_missing_cells_with_compatible_vintage(tmp_path, monkeypatch):
    primary = sheet(2021)
    coarse = sheet(2024, char_przestrz="5.00 m")
    shifted = sheet(2026, zrodlo_danych="Zdj. lotnicze")
    older = sheet(2025, zrodlo_danych="Zdj. lotnicze")
    candidate = terrain._coverage_choices(primary, [coarse, shifted, older])
    by_url = {
        primary["url_do_pobrania"]: ascii_grid().replace(b"20 20 20 20", b"20 -9999 20 20"),
        shifted["url_do_pobrania"]: ascii_grid(x=0.5, fill=100),
        older["url_do_pobrania"]: ascii_grid(fill=21),
    }
    monkeypatch.setattr(terrain, "RAW", tmp_path)
    monkeypatch.setattr(terrain.sources, "cached_get", lambda url, **_: by_url[url])
    grid, *_spatial, meta = terrain._assemble_dem((0, 0, 4, 4), [candidate])
    np.testing.assert_array_equal(grid, np.tile([20, 21, 20, 20], (4, 1)))
    assert len(meta["sheets_info"]) == 2
    assert meta["sheets_info"][-1]["archive_fallback"]["reason"] == "native_archive_nodata"
    recorded = sources_used({"id": "302100"}, {"dem_meta": meta}, {}, {}, None, "2024-07-18")
    assert len({item["id"] for item in recorded}) == len(recorded)
    with pytest.raises(terrain.NmtCoverageUnavailable):
        terrain._assemble_dem((0, 0, 4, 4), [primary, coarse])


def test_official_xyz_archive_fills_a_native_grid_without_interpolation(tmp_path):
    from zipfile import ZipFile

    path = tmp_path / "native.xyz.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("sheet.xyz", "1 0 12\n0 1 13\n1 1 -9999\n0 0 14\n")
    header, grid = terrain._parse_xyz(path, 1)
    np.testing.assert_array_equal(grid, [[13, np.nan], [14, 12]])
    assert terrain._sheet_origin(header) == (-0.5, 1.5)
    with pytest.raises(ValueError, match="declared native lattice"):
        terrain._parse_xyz(path, 0.75)


def test_native_alternates_acquire_one_rank_round_across_neighbors(tmp_path, monkeypatch):
    primary_a = sheet(2020, godlo="a")
    primary_b = sheet(2021, godlo="b")
    alt_a = sheet(2025, godlo="a", url_do_pobrania="https://example.test/a-2025.asc")
    alt_b = sheet(2025, godlo="b", url_do_pobrania="https://example.test/b-2025.asc")
    unnecessary = sheet(2023, godlo="a")
    candidates = [alt_a, alt_b, unnecessary]
    by_url = {
        u["url_do_pobrania"]: ascii_grid().replace(b"20 20 20 20", row)
        for u, row in (
            (primary_a, b"20 -9999 -9999 -9999"),
            (primary_b, b"-9999 -9999 -9999 24"),
            (alt_a, b"-9999 22 -9999 -9999"),
            (alt_b, b"-9999 -9999 23 -9999"),
        )
    }
    monkeypatch.setattr(terrain, "RAW", tmp_path)
    monkeypatch.setattr(terrain.sources, "cached_get", lambda url, **_: by_url[url])
    plan = [terrain._coverage_choices(row, candidates) for row in [primary_a, primary_b]]
    grid, *_ = terrain._assemble_dem((0, 0, 4, 4), plan)
    np.testing.assert_array_equal(grid, np.tile([20, 22, 23, 24], (4, 1)))
