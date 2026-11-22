import json
import shutil

import numpy as np
import pytest
from test_nmt_cog import prepared_region, range_server

from dzialki import nmt_cog, nmt_cog_catalog, terrain


def test_catalog_loads_only_needed_regions_and_preserves_native_seam(
    tmp_path, monkeypatch
):
    full = tmp_path / "full"
    root = tmp_path / "edition"
    shapes = prepared_region(full)
    left_grid = next(full.glob("left*.npy"))
    values = np.load(left_grid).astype(np.float64)
    np.save(left_grid, (np.rint(values * 100) / 100).astype(np.float32))
    for name, extent, sheets in (
        ("left", [0, 0, 1200, 1000], shapes[:1]),
        ("right", [1200, 0, 2400, 1000], shapes[1:]),
        ("unrelated", [3000, 0, 4000, 1000], shapes[:1]),
    ):
        prepared = tmp_path / name
        shutil.copytree(full, prepared)
        index = prepared / "index.json"
        index.write_text(json.dumps({"version": 1, "bounds": extent, "sheets": sheets}))
        exported = nmt_cog.export_region(
            prepared, root / name, integer_centimetres=True
        )
        manifest = json.loads(exported.read_text())
        assert ("cog_offset_cm" in manifest["sheets"][0]) == (name != "right")
    catalog = nmt_cog_catalog.publish_catalog(root)
    area = (1119.5, 565, 1270.5, 693.5)
    expected = terrain._assemble_dem(area, shapes, raw=full, local_only=True)
    with range_server(root) as (origin, requests):
        actual = nmt_cog_catalog.load_window(area, None, origin)
        assert expected[1:] == actual[1:]
        np.testing.assert_array_equal(expected[0], actual[0])
        assert sorted(name for name, _, _ in requests if name.endswith(".json")) == [
            "catalog.json",
            "left/index.json",
            "right/index.json",
        ]
    # Uncovered catalogues and failed immutable checks return to the archive path.
    (root / "right" / "index.json").write_text("{}")
    with range_server(root) as (origin, requests):
        assert (
            nmt_cog_catalog.load_window((1100, 565, 2800, 690), catalog, origin) is None
        )
        assert requests == []
        monkeypatch.setenv("KOWR_NMT_COG_CATALOG", str(catalog))
        monkeypatch.setenv("KOWR_NMT_COG_BASE_URL", origin)
        monkeypatch.setenv("KOWR_NMT_REGION", str(full))
        actual = terrain.load_dem(area, buffer=0)
        np.testing.assert_array_equal(expected[0], actual[0])
        assert expected[1:] == actual[1:]


def test_resumes_identical_objects_and_preserves_watermark(tmp_path):
    prepared = tmp_path / "original"
    prepared_region(prepared)
    output = tmp_path / "edition"
    with pytest.raises(OSError, match="watermark"):
        nmt_cog.export_region(prepared, output, min_free_bytes=10**20)
    assert not (output / "index.json").exists()
    index = nmt_cog.export_region(prepared, output)
    index.unlink()
    assets = {path: path.stat().st_mtime_ns for path in output.glob("*.tif")}
    nmt_cog.export_region(prepared, output, min_free_bytes=10**20)
    assert {path: path.stat().st_mtime_ns for path in output.glob("*.tif")} == assets


def test_centimetre_encoding_preserves_optional_nodata_and_rejects_extra_precision():
    original = np.array([[-12.31, 16.25], [99.99, np.nan]], dtype=np.float32)
    packed, offset = nmt_cog._encode_centimetres(original)
    assert packed.dtype == np.uint16
    assert packed[1, 1] == 65535
    np.testing.assert_array_equal(nmt_cog._decode_centimetres(packed, offset), original)
    off_grid = np.array([[1.234]], dtype=np.float32)
    assert nmt_cog._encode_centimetres(off_grid)[1] is None


def test_at_region_edge_requires_all_preferred_sources_and_valid_pixels(tmp_path):
    prepared = tmp_path / "source"
    left, right = prepared_region(prepared)
    manifest = prepared / "index.json"
    # Both original full sheets are stored, with only the inner strip certified.
    manifest.write_text(json.dumps({"version": 1, "bounds": [0, 0, 1230, 1000], "sheets": [left, right]}))
    output = tmp_path / "edition"
    nmt_cog.export_region(prepared, output / "inner")
    catalog = nmt_cog_catalog.publish_catalog(output)
    area = (1150, 400, 1300, 570)
    expected = terrain._assemble_dem(area, [left, right], raw=prepared, local_only=True)
    with range_server(output) as (origin, requests):
        actual = nmt_cog_catalog.load_window(area, catalog, origin, edge_sources=lambda: [left, right])
        assert actual[1:] == expected[1:]
        np.testing.assert_array_equal(actual[0], expected[0])
        for mismatch in ({"url_do_pobrania": "https://example.test/newer.asc"}, {"year": 2026}):
            requests.clear()
            assert nmt_cog_catalog.load_window(
                area, catalog, origin, edge_sources=lambda: [left, right | mismatch]
            ) is None
            assert all(path.endswith(".json") for path, *_ in requests)
        assert nmt_cog_catalog.load_window(area, catalog, origin, edge_sources=lambda: [left]) is None
