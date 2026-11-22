import numpy as np
import pytest

from dzialki import nmt_overview

RESPONSE = b"""ncols 2
nrows 2
xllcorner 100.0000001
yllcorner 200
cellsize 5.0000000001
10 11
12 13
"""


def test_grid_request_covers_full_outward_snapped_buffer():
    params, origin = nmt_overview.query((103, 207, 113, 221), 300)
    assert params["BBOX"] == "-200,-95,415,525"
    assert (params["WIDTH"], params["HEIGHT"]) == (123, 124)
    assert origin == (-200, -95, 525)
    assert params["COVERAGE"] == "DTM_PL-EVRF2007-NH"
    assert params["CRS"] == params["RESPONSE_CRS"] == "EPSG:2180"


def test_grid_rejects_oversized_requests():
    with pytest.raises(ValueError, match="export size"):
        nmt_overview.query((0, 0, 3000, 3000), 300)


def test_load_accepts_numerical_full_5m_grid(monkeypatch):
    async def download(params):
        assert params["BBOX"] == "100,200,110,210"
        return RESPONSE

    def unavailable(*_):
        raise ValueError("missing tile")

    monkeypatch.setattr(nmt_overview.nmt_tiles, "load", unavailable)
    monkeypatch.setattr(nmt_overview, "_download", download)
    grid, xmin, north, cell, metadata = nmt_overview.load_dem((100, 200, 110, 210), 0)
    assert (xmin, north, cell) == (100, 210, 5)
    np.testing.assert_array_equal(grid, [[10, 11], [12, 13]])
    assert metadata["overview_source"] == "wcs"


@pytest.mark.parametrize(
    "body",
    [
        b"<?xml version='1.0'?>\n<ServiceExceptionReport />\n",
        RESPONSE.replace(b"5.0000000001", b"1"),
        RESPONSE.replace(b"100.0000001", b"95"),
        RESPONSE.replace(b"12 13\n", b""),
        RESPONSE.replace(b"12 13", b"12 -9999"),
        RESPONSE.replace(b"12 13", b"12 inf"),
        RESPONSE.replace(b"10 11", b"NODATA_value -8888\n10 -8888"),
    ],
)
def test_grid_rejects_wrong_resolution_wrong_registration_and_missing_cells(body):
    with pytest.raises(ValueError):
        nmt_overview._decode(body, 2, 2, 100, 200)


def test_selects_complete_tile_grid_without_requesting_wcs(monkeypatch):
    grid = np.full((2, 2), 12, dtype=np.float32)

    def load(bounds, width, height, cell):
        assert bounds == (100, 200, 110, 210)
        assert (width, height, cell) == (2, 2, 5)
        return grid

    async def unexpected_wcs(_):
        pytest.fail("A complete tile mosaic must not trigger a WCS request")

    monkeypatch.setattr(nmt_overview.nmt_tiles, "load", load)
    monkeypatch.setattr(nmt_overview, "_download", unexpected_wcs)
    values, _, _, _, metadata = nmt_overview.load_dem((100, 200, 110, 210), 0)
    assert metadata["overview_source"] == "mapterhorn"
    np.testing.assert_array_equal(values, grid)
