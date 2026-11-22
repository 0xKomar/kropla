import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform

from dzialki import soilgrids


def test_prepared_awc_preserves_grid_and_masks_unavailable_cells(tmp_path, monkeypatch):
    path = tmp_path / "retention.tif"
    crs = "+proj=igh +datum=WGS84 +units=m"
    xs, ys = transform("EPSG:4326", crs, [20.0], [52.0])
    capacity, wilting = [250, 300, 350, 400, 450], [100, 125, 150, 175, 200]
    values = np.array(capacity + wilting, dtype="int16")
    grid = np.broadcast_to(values[:, None, None], (10, 1, 2)).copy()
    grid[8, 0, 1] = -32768
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=2,
        height=1,
        count=10,
        dtype="int16",
        crs=crs,
        nodata=-32768,
        transform=from_origin(xs[0] - 100, ys[0] + 100, 250, 250),
    ) as dataset:
        dataset.write(grid)
        for index, band in enumerate(soilgrids.BANDS, 1):
            dataset.set_band_description(index, band)
    monkeypatch.setenv(soilgrids.PREPARED_ENV, str(path))

    assert soilgrids.prepared_awc(20.0, 52.0) == {"awc_mm": 222.5, "prepared": True}
    lon, lat = transform(crs, "EPSG:4326", [xs[0] + 250], ys)
    assert soilgrids.prepared_awc(lon[0], lat[0]) is None
    assert soilgrids.prepared_awc(25.0, 52.0) is None

    from prepare_soilgrids import export_cog
    from test_nmt_cog import range_server

    remote = tmp_path / "remote"
    remote.mkdir()
    export_cog(path, remote / "retention.tif")
    monkeypatch.delenv(soilgrids.PREPARED_ENV)
    with range_server(remote) as (origin, calls):
        monkeypatch.setenv(soilgrids.STATIC_ENV, origin + "/retention.tif")
        assert soilgrids.prepared_awc(20.0, 52.0) == {"awc_mm": 222.5, "prepared": True}
        assert soilgrids.prepared_awc(lon[0], lat[0]) is None
        assert calls
