"""Read Mapterhorn's Terrarium tiles for the explicitly approximate terrain overview."""

from __future__ import annotations

import asyncio
import math
import warnings

import httpx
import numpy as np
from rasterio.errors import NotGeoreferencedWarning
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform_bounds

ATTRIBUTION_URL = "https://mapterhorn.com/attribution/"
URL = "https://tiles.mapterhorn.com/{z}/{x}/{y}.webp"
ZOOM = 15
TILE_SIZE = 512
HALF_WORLD_M = 20037508.342789244
TILE_M = 2 * HALF_WORLD_M / (1 << ZOOM)
PIXEL_M = TILE_M / TILE_SIZE
MAX_TILES = 32
MAX_TILE_BYTES = 768 * 1024
DEADLINE_S = 6.0


def _tile_bounds(bounds):
    west, south, east, north = transform_bounds("EPSG:2180", "EPSG:3857", *bounds)
    # Include a one-pixel halo so bilinear interpolation has support at a tile edge.
    return (
        math.floor((west - PIXEL_M + HALF_WORLD_M) / TILE_M),
        math.floor((HALF_WORLD_M - north - PIXEL_M) / TILE_M),
        math.floor((east + PIXEL_M + HALF_WORLD_M) / TILE_M),
        math.floor((HALF_WORLD_M - south + PIXEL_M) / TILE_M),
    )


def _decode(payload):
    if payload[:4] != b"RIFF" or payload[8:16] != b"WEBPVP8L":
        raise ValueError("Expected a lossless WebP Terrarium tile")
    # Tile georeferencing comes from its XYZ coordinates, not from its WebP header.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with MemoryFile(bytes(payload)) as source, source.open() as dataset:
            if (
                dataset.driver != "WEBP"
                or dataset.shape != (TILE_SIZE, TILE_SIZE)
                or dataset.count != 3
                or dataset.dtypes != ("uint8", "uint8", "uint8")
            ):
                raise ValueError("Unexpected Terrarium tile dimensions or bands")
            red, green, blue = dataset.read(out_dtype="float32")
    return red * 256 + green + blue / 256 - 32768


async def _download(positions):
    limit = asyncio.Semaphore(4)
    async with (
        asyncio.timeout(DEADLINE_S),
        httpx.AsyncClient(timeout=httpx.Timeout(DEADLINE_S, connect=3.0)) as client,
    ):

        async def read(x, y):
            payload = bytearray()
            async with (
                limit,
                client.stream("GET", URL.format(z=ZOOM, x=x, y=y)) as response,
            ):
                response.raise_for_status()
                async for block in response.aiter_bytes():
                    if len(payload) + len(block) > MAX_TILE_BYTES:
                        raise ValueError(
                            "Terrarium tile exceeds the transfer size limit"
                        )
                    payload.extend(block)
            return payload

        # TaskGroup cancels other tile reads if one fails.
        tasks = []
        failure = None
        try:
            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(read(x, y)) for x, y in positions]
        except* (httpx.HTTPError, ValueError) as error:
            failure = error
        if failure is not None:
            raise ValueError(
                "Could not acquire a complete Terrarium tile window"
            ) from failure
        return [task.result() for task in tasks]


def load(bounds, width, height, cell):
    """Reproject one complete tile mosaic to the requested outward-snapped grid."""
    west, _, _, north = bounds
    xmin, ymin, xmax, ymax = _tile_bounds(bounds)
    columns, rows = xmax - xmin + 1, ymax - ymin + 1
    if columns <= 0 or rows <= 0 or rows * columns > MAX_TILES:
        raise ValueError("Overview terrain needs too many tiles")
    positions = [(x, y) for y in range(ymin, ymax + 1) for x in range(xmin, xmax + 1)]
    contents = asyncio.run(_download(positions))
    mosaic = np.empty((rows * TILE_SIZE, columns * TILE_SIZE), dtype=np.float32)
    for (x, y), payload in zip(positions, contents, strict=True):
        row, col = (y - ymin) * TILE_SIZE, (x - xmin) * TILE_SIZE
        mosaic[row : row + TILE_SIZE, col : col + TILE_SIZE] = _decode(payload)
    values = np.full((height, width), np.nan, dtype=np.float32)
    reproject(
        mosaic,
        values,
        src_crs="EPSG:3857",
        src_transform=from_origin(
            xmin * TILE_M - HALF_WORLD_M, HALF_WORLD_M - ymin * TILE_M, PIXEL_M, PIXEL_M
        ),
        dst_crs="EPSG:2180",
        dst_transform=from_origin(west, north, cell, cell),
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    if not np.isfinite(values).all():
        raise ValueError("Incomplete terrain coverage after Terrarium reprojection")
    return values
