import hashlib
import json

import numpy as np
from shapely.geometry import box
from test_nmt_cog import range_server

from dzialki import nmt_cog_catalog, nmt_grid


def test_fixed_grid_is_stable_and_resume_keeps_exact_neighbor_cogs(tmp_path, monkeypatch):
    requested = (100.5, 120.1, 1100.1, 800.5)
    planned = list(nmt_grid.plan(requested, 0, 3))
    assert [cell.name for _, cell in planned] == ["grid-0-0", "grid-1-0"]
    assert planned[0][1].bounds == (-300, -300, 1300, 1300)
    assert planned[1][1].bounds == (700, -300, 2300, 1300)
    url = "https://example.test/nmt.asc"
    identity = hashlib.sha256(url.encode()).hexdigest()[:16]
    sheet = {
        "godlo": "example",
        "year": 2025,
        "geometry": box(-300, -300, 2300, 1300).__geo_interface__,
        "char_przestrz": "1.00 m",
        "zrodlo_danych": "Skaning laserowy",
        "uklad_xy": "PL-1992",
        "uklad_h": "PL-EVRF2007-NH",
        "url_do_pobrania": url,
    }
    prepared = []

    def regional(bounds, raw, **kwargs):
        raw.mkdir(exist_ok=True)
        prepared.append(bounds)
        assert kwargs == {
            "max_archives": nmt_grid.MAX_ARCHIVES, "one_metre_only": True,
            "archives_only": True, "verify_window": True,
        }
        stem = raw / f"example_2025_{identity}"
        values = np.full((1600, 2600), 24, dtype=np.float32)
        np.save(stem.with_suffix(".npy"), values)
        stem.with_suffix(".hdr.json").write_text(json.dumps({
            "ncols": 2600, "nrows": 1600, "xllcorner": -300, "yllcorner": -300,
            "cellsize": 1, "source_url": url,
        }))
        return {"version": 1, "bounds": bounds, "sheets": [sheet.copy()]}

    monkeypatch.setattr(nmt_grid.nmt_region, "prepare_region", regional)
    release, scratch = tmp_path / "edition", tmp_path / "scratch"
    first = nmt_grid.prepare_cells(requested, release, 0, 1, scratch=scratch)
    second = nmt_grid.prepare_cells(requested, release, 0, 1, scratch=scratch)
    third = nmt_grid.prepare_cells(requested, release, 0, 1, scratch=scratch)
    assert first == {"prepared": ["grid-0-0"], "already_verified": [], "failed": [], "next_offset": 1}
    assert second["prepared"] == ["grid-1-0"]
    assert third["already_verified"] == ["grid-0-0", "grid-1-0"]
    assert len(prepared) == 2
    assert not list(scratch.iterdir())
    west = next((release / "grid-0-0").glob("*.tif"))
    east = next((release / "grid-1-0").glob("*.tif"))
    assert west.stat().st_ino == east.stat().st_ino

    nmt_cog_catalog.publish_catalog(release)
    with range_server(release) as (origin, requests):
        terrain, *_ = nmt_cog_catalog.load_window((650, 150, 1350, 420), None, origin)
        assert terrain.shape == (270, 700)
        assert np.all(terrain == 24)
        assert sorted(name for name, _, _ in requests if name.endswith(".json")) == [
            "catalog.json", "grid-0-0/index.json", "grid-1-0/index.json",
        ]
