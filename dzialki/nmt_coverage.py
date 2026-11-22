"""Fail early only when bounded official ASC headers prove a native extent gap."""

from __future__ import annotations

import asyncio
import math
import re
from urllib.parse import urlsplit

import httpx
from shapely.errors import ShapelyError
from shapely.geometry import box, shape
from shapely.ops import unary_union

_HEADER_BYTES = 4096
_MAX_REQUESTS = 8
_RANGE = re.compile(r"bytes 0-(\d+)/(\d+)")


def _placement(area, payload, resolution):
    """Return the maximum covered target cells using the runtime's placement rules."""
    lines = payload.split(b"\n", 6)
    if len(lines) < 7:
        raise ValueError("Incomplete ASC header")
    header = {}
    for line in lines[:6]:
        key, value = line.decode("ascii").lower().split()
        header[key] = float(value)
    if (
        len(header) != 6
        or "nodata_value" not in header
        or any(not math.isfinite(value) for value in header.values())
    ):
        raise ValueError("Invalid ASC header")
    if header["cellsize"] != resolution or resolution not in (0.5, 1.0):
        raise ValueError("Archive spacing differs from the index")
    columns, rows = header["ncols"], header["nrows"]
    if not all(value.is_integer() and 0 < value <= 20000 for value in (columns, rows)):
        raise ValueError("Invalid ASC grid dimensions")
    if "xllcenter" in header and "yllcenter" in header:
        west, south = (
            header["xllcenter"] - resolution / 2,
            header["yllcenter"] - resolution / 2,
        )
    else:
        west, south = header["xllcorner"], header["yllcorner"]
    north = south + rows * resolution
    x0, _, _, y1 = area
    x, y = -round(x0 - west), -round(north - y1)
    return box(
        x, y, x + math.ceil(columns * resolution), y + math.ceil(rows * resolution)
    )


async def _header(client, source):
    from .nmt_archive import record

    response = None
    success = False
    try:
        async with client.stream(
            "GET",
            source,
            headers={
                "Range": f"bytes=0-{_HEADER_BYTES - 1}",
                "Accept-Encoding": "identity",
            },
        ) as response:
            match = _RANGE.fullmatch(response.headers.get("Content-Range", ""))
            if (
                response.status_code != 206
                or match is None
                or response.headers.get("Content-Encoding", "identity").lower()
                != "identity"
            ):
                raise ValueError("The provider does not support a bounded ASC prefix")
            end, size = map(int, match.groups())
            if not 0 <= end < size or end != min(size, _HEADER_BYTES) - 1:
                raise ValueError("Unexpected ASC prefix size")
            result = bytearray()
            async for chunk in response.aiter_raw():
                if len(chunk) > end + 1 - len(result):
                    raise ValueError("Oversized ASC prefix")
                result.extend(chunk)
            if len(result) != end + 1:
                raise ValueError("Truncated ASC prefix")
            success = True
            return result
    finally:
        record(
            source,
            "prefix",
            "GET",
            response.status_code if response is not None else 0,
            response.num_bytes_downloaded if response is not None else 0,
            success,
            f"bytes=0-{_HEADER_BYTES - 1}",
        )


async def _headers(urls):
    try:
        async with (
            asyncio.timeout(4),
            httpx.AsyncClient(timeout=2) as client,
            asyncio.TaskGroup() as group,
        ):
            tasks = [group.create_task(_header(client, url)) for url in urls]
    except (ExceptionGroup, TimeoutError):
        return None
    return [task.result() for task in tasks]


def archive_window_impossible(area, sheets):
    """Index geometry triggers a probe. Only exact archive extents can reject a window."""
    try:
        sources = {
            option["url_do_pobrania"]: option
            for sheet in sheets
            for option in (
                sheet,
                *sheet.get("archive_alternates", []),
                *sheet.get("coverage_alternates", []),
            )
        }
        if not 0 < len(sources) <= _MAX_REQUESTS:
            return False
        envelopes = unary_union(
            [shape(sheet["geometry"]).envelope for sheet in sources.values()]
        )
        if envelopes.covers(box(*area)):
            return False
        for url in sources:
            origin = urlsplit(url)
            if (
                origin.netloc != "opendata.geoportal.gov.pl"
                or origin.scheme != "https"
                or not origin.path.lower().endswith(".asc")
            ):
                return False
        prefixes = asyncio.run(_headers(sources))
        if prefixes is None:
            return False
        cells = unary_union(
            [
                _placement(area, prefix, float(sheet["char_przestrz"].split()[0]))
                for prefix, sheet in zip(prefixes, sources.values(), strict=True)
            ]
        )
        x0, y0, x1, y1 = area
        width, height = round(x1 - x0), round(y1 - y0)
        return width > 0 and height > 0 and not cells.covers(box(0, 0, width, height))
    except (KeyError, ValueError, TypeError, ShapelyError):
        return False
