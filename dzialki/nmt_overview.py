"""Read a bounded numerical terrain grid for the explicit 5 m overview."""

from __future__ import annotations

import asyncio
import io
import math

import httpx
import numpy as np
from rasterio.errors import RasterioError

from . import nmt_tiles

URL = (
    "https://mapy.geoportal.gov.pl/wss/service/PZGIK/NMT/GRID1/WCS/DigitalTerrainModel"
)
COVERAGE = "DTM_PL-EVRF2007-NH"
CELL_M = 5.0
MAX_CELLS = 280_000  # GUGiK documents a 7 km² limit for one export.
MAX_BYTES = 12 * 1024 * 1024
TRANSFER_LIMIT_S = 16.0
_HEADER = {"ncols", "nrows", "xllcorner", "yllcorner", "cellsize", "nodata_value"}


def query(bounds, buffer):
    xmin, ymin, xmax, ymax = bounds
    west = math.floor((xmin - buffer) / CELL_M) * CELL_M
    south = math.floor((ymin - buffer) / CELL_M) * CELL_M
    east = math.ceil((xmax + buffer) / CELL_M) * CELL_M
    north = math.ceil((ymax + buffer) / CELL_M) * CELL_M
    width, height = int((east - west) / CELL_M), int((north - south) / CELL_M)
    if width <= 0 or height <= 0 or width * height > MAX_CELLS:
        raise ValueError("The requested 5 m terrain window exceeds the WCS export size")
    return {
        "SERVICE": "WCS",
        "VERSION": "1.0.0",
        "REQUEST": "GetCoverage",
        "COVERAGE": COVERAGE,
        "CRS": "EPSG:2180",
        "RESPONSE_CRS": "EPSG:2180",
        "FORMAT": "AAIGRID",
        "BBOX": f"{west:g},{south:g},{east:g},{north:g}",
        "WIDTH": width,
        "HEIGHT": height,
    }, (west, south, north)


def _decode(content, width, height, west, south):
    source = io.BytesIO(content)
    header = {}
    while len(header) < len(_HEADER):
        start = source.tell()
        line = source.readline(256).split()
        key = line[0].lower().decode("ascii") if line else ""
        if key not in _HEADER:
            source.seek(start)
            break
        if len(line) != 2 or key in header:
            raise ValueError("Invalid WCS grid header")
        header[key] = float(line[1])
    if (
        not _HEADER.difference({"nodata_value"}).issubset(header)
        or header["ncols"] != width
        or header["nrows"] != height
        or not math.isclose(header["cellsize"], CELL_M, abs_tol=0.001)
        or not math.isclose(header["xllcorner"], west, abs_tol=0.01)
        or not math.isclose(header["yllcorner"], south, abs_tol=0.01)
    ):
        raise ValueError("WCS returned an unexpected grid extent or sample spacing")
    values = np.loadtxt(source, dtype=np.float32, ndmin=2, comments=None)
    nodata = header.get("nodata_value", -9999.0)
    if (
        values.shape != (height, width)
        or not np.isfinite(values).all()
        or (values == nodata).any()
    ):
        raise ValueError("WCS returned incomplete 5 m terrain coverage")
    return values


async def _download(params):
    payload = bytearray()
    async with (
        asyncio.timeout(TRANSFER_LIMIT_S),
        httpx.AsyncClient(
            timeout=httpx.Timeout(TRANSFER_LIMIT_S, connect=3.0), follow_redirects=False
        ) as client,
        client.stream(
            "GET", URL, params=params, headers={"Accept-Encoding": "identity"}
        ) as response,
    ):
        response.raise_for_status()
        if (
            response.status_code != 200
            or response.headers.get("content-encoding", "identity") != "identity"
        ):
            raise ValueError("Unexpected WCS HTTP response")
        async for chunk in response.aiter_raw():
            if len(payload) + len(chunk) > MAX_BYTES:
                raise ValueError(
                    "WCS returned a terrain grid that exceeds the transfer size limit"
                )
            payload.extend(chunk)
    return payload


def load_dem(bounds, buffer=300.0):
    """Return a complete 5 m overview from the tile mosaic or the WCS export."""
    params, (west, south, north) = query(bounds, buffer)
    width, height = params["WIDTH"], params["HEIGHT"]
    east = west + width * CELL_M
    source = "mapterhorn"
    try:
        values = nmt_tiles.load((west, south, east, north), width, height, CELL_M)
    except (TimeoutError, ValueError, RasterioError):
        source = "wcs"
        payload = asyncio.run(_download(params))
        values = _decode(payload, width, height, west, south)
    return (
        values,
        west,
        north,
        CELL_M,
        {"sheets": [], "sheets_info": [], "overview_source": source},
    )
