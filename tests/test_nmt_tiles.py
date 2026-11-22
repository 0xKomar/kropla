import warnings

import numpy as np
import pytest
from rasterio.errors import NotGeoreferencedWarning
from rasterio.io import MemoryFile

from dzialki import nmt_tiles


def test_decodes_lossless_rgb_terrarium_pixels():
    bands = np.broadcast_to(
        np.array([128, 42, 128], dtype=np.uint8)[:, None, None], (3, 512, 512)
    )
    with warnings.catch_warnings(), MemoryFile() as memory:
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with memory.open(
            driver="WEBP", width=512, height=512, count=3, dtype="uint8", lossless="YES"
        ) as raster:
            raster.write(bands)
        data = memory.read()
    np.testing.assert_array_equal(nmt_tiles._decode(data), np.full((512, 512), 42.5))


def test_mosaics_tiles_before_reprojection_and_rejects_incomplete_result(monkeypatch):
    async def download(positions):
        assert positions == [(10, 20), (11, 20)]
        return [10, 20]

    monkeypatch.setattr(nmt_tiles, "_tile_bounds", lambda _: (10, 20, 11, 20))
    monkeypatch.setattr(nmt_tiles, "_download", download)
    monkeypatch.setattr(nmt_tiles, "_decode", lambda value: value)

    def incomplete_reprojection(source, target, **_):
        np.testing.assert_equal(source[:, :512], 10)
        np.testing.assert_equal(source[:, 512:], 20)
        target[0] = 15

    monkeypatch.setattr(nmt_tiles, "reproject", incomplete_reprojection)
    with pytest.raises(ValueError, match="Incomplete terrain coverage"):
        nmt_tiles.load((100, 200, 110, 210), 2, 2, 5)


def test_overview_report_credits_actual_tiled_source():
    from datetime import date

    import parcel_report

    sources = parcel_report.sources_used(
        {"id": "200702_2.0001.81"},
        {"dem_meta": {"overview_source": "mapterhorn"}},
        {},
        {},
        None,
        date(2024, 7, 18),
        overview=True,
    )
    entry = next(source for source in sources if source["id"].startswith("nmt_"))
    assert entry["id"] == "nmt_mapterhorn_5m"
    assert entry["used_for"] == "terrain_overview"
    assert entry["url"] == nmt_tiles.ATTRIBUTION_URL
    assert not entry["data_date"]
