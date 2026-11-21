"""Read prepared SoilGrids 2.0 retention means without resampling its native grid."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import rasterio
from rasterio.errors import RasterioError
from rasterio.warp import transform

PREPARED_ENV = "PARCELS_SOILGRIDS_RETENTION"
STATIC_ENV = "PARCELS_SOILGRIDS_STATIC_URL"
PROPERTIES = ("wv0033", "wv1500")
DEPTHS = (
    ("0-5cm", 50),
    ("5-15cm", 100),
    ("15-30cm", 150),
    ("30-60cm", 300),
    ("60-100cm", 400),
)
BANDS = tuple(f"{prop}_{depth}_mean" for prop in PROPERTIES for depth, _ in DEPTHS)
SOURCE_RECORDS = (
    "https://doi.org/10.17027/isric-soilgrids.14e7c761-6f87-4f4c-9035-adb282439a44",
    "https://doi.org/10.17027/isric-soilgrids.f5a1188a-09f8-4ef6-b841-93f08e3903f4",
)


def prepared_awc(lon: float, lat: float) -> dict | None:
    configured = os.environ.get(PREPARED_ENV)
    remote = not bool(configured)
    if configured:
        if not Path(configured).is_file():
            return None
        path = configured
    else:
        url = os.environ.get(STATIC_ENV)
        if not url:
            return None
        origin = urlsplit(url)
        if (
            (
                origin.scheme != "https"
                and not (
                    origin.scheme == "http"
                    and origin.hostname
                    in {
                        "127.0.0.1",
                        "::1",
                        "localhost",
                    }
                )
            )
            or not origin.hostname
            or origin.username
            or origin.password
            or origin.query
            or origin.fragment
        ):
            return None
        path = f"/vsicurl/{url}"
    try:
        with (
            rasterio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                GDAL_HTTP_CONNECTTIMEOUT="3",
                GDAL_HTTP_TIMEOUT="5",
                GDAL_HTTP_MAX_RETRY="0",
                CPL_VSIL_CURL_USE_HEAD="YES",
            ),
            rasterio.open(path) as source,
        ):
            if (
                source.descriptions != BANDS
                or source.crs is None
                or source.res != (250.0, 250.0)
                or source.nodata != -32768
                or (remote and source.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") != "COG")
            ):
                return None
            xs, ys = transform("EPSG:4326", source.crs, [lon], [lat])
            vals = next(source.sample(zip(xs, ys), masked=True))
    except (OSError, RasterioError, ValueError):
        return None
    if np.any(np.ma.getmaskarray(vals)):
        return None
    capacity, wilting = np.split(vals.astype(float), 2)
    awc = float(
        sum(
            (fc - wp) / 1000 * thickness
            for fc, wp, (_, thickness) in zip(capacity, wilting, DEPTHS)
        )
    )
    return {"awc_mm": awc, "prepared": True} if awc > 0 else None
