"""Batch-read cells from a single original CLMS NetCDF on the public FMI mirror."""
from __future__ import annotations

import io
import re
import zlib
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlsplit

import h5py
import numpy as np
import requests

from .swi_region import HEIGHT, WIDTH, grid_cell

MIRROR = "https://copernicus.data.lit.fmi.fi/land/eu_swi1km"
STAC = "https://stac.dataspace.copernicus.eu/v1/collections"
VARIABLES = ("SWI_010", "SWI_020", "QFLAG_010", "QFLAG_020", "SSF")
RANGE_PATTERN = re.compile(r"bytes (\d+)-(\d+)/(\d+)")
ASSET_NAME = re.compile(r"c_gls_SWI1km_(\d{8})1200_CEURO_SCATSAR_V(\d+\.\d+\.\d+)\.nc")
BLOCK = 65536
PREFIX_BLOCK = 262144
SOURCE_TIMEOUT = (5, 15)


class SourceError(Exception):
    """No matching source object or invalid source response."""


class RangeReader(io.RawIOBase):
    """Seekable HTTP object with bounded cached blocks and source revision checks."""

    def __init__(self, url):
        self.url = url
        self.session = requests.Session()
        self.position = 0
        self.length = None
        self.etag = None
        self.bytes = 0
        self.requests = 0
        self.cache = {}

    def close(self):
        self.session.close()
        super().close()

    def fetch(self, start, length):
        key = (start, length)
        if key in self.cache:
            return self.cache[key]
        end = start + length - 1
        headers = {"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}
        if self.etag:
            headers["If-Match"] = self.etag
        with self.session.get(self.url, headers=headers, stream=True, timeout=SOURCE_TIMEOUT) as response:
            match = RANGE_PATTERN.fullmatch(response.headers.get("Content-Range", ""))
            etag = response.headers.get("ETag")
            if (response.status_code != 206 or match is None or not etag
                    or etag.startswith("W/") or (self.etag and self.etag != etag)):
                raise SourceError(f"Expected a consistent HTTP range, got HTTP {response.status_code}")
            got_start, got_end, total = map(int, match.groups())
            if (start, end) != (got_start, got_end) or (self.length and self.length != total):
                raise SourceError("Unexpected byte range")
            data = response.content
        if len(data) != length:
            raise SourceError("Truncated byte range")
        self.etag = etag
        self.length = total
        self.cache[key] = data
        self.bytes += len(data)
        self.requests += 1
        return data

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_CUR:
            offset += self.position
        elif whence == io.SEEK_END:
            if self.length is None:
                self.fetch(0, BLOCK)
            offset += self.length
        self.position = offset
        return offset

    def tell(self):
        return self.position

    def readinto(self, buffer):
        if self.length is None:
            self.fetch(0, BLOCK)
        length = min(len(buffer), max(0, self.length - self.position))
        if length > BLOCK:
            buffer[:length] = self.fetch(self.position, length)
            self.position += length
            return length
        copied = 0
        while copied < length:
            index = self.position // BLOCK * BLOCK
            offset = self.position - index
            data = self.fetch(index, min(BLOCK, self.length - index))
            part = min(length - copied, len(data) - offset)
            buffer[copied:copied + part] = data[offset:offset + part]
            self.position += part
            copied += part
        return length


def _asset_parts(day, url):
    name = urlsplit(url).path.rsplit("/", 1)[-1]
    match = ASSET_NAME.fullmatch(name)
    if not match or match.group(1) != day.strftime("%Y%m%d"):
        raise SourceError("Asset name must identify the requested European SCATSAR SWI date")
    version = match.group(2)
    return f"swi_europe_1km_daily_v{version[0]}", version


def catalogue_asset(day: date) -> str:
    """Resolve the revision advertised by CDSE, then address its FMI NetCDF copy."""
    major = 1 if day < date(2025, 7, 14) else 2
    collection = f"clms_swi_europe_1km_daily_v{major}_nc"
    response = requests.get(
        f"{STAC}/{collection}/items",
        params={"datetime": f"{day}T00:00:00Z/{day}T23:59:59Z", "limit": 8},
        timeout=SOURCE_TIMEOUT,
    )
    response.raise_for_status()
    assets = []
    for item in response.json()["features"]:
        name = item["id"].removesuffix("_nc") + ".nc"
        if name.startswith(f"c_gls_SWI1km_{day:%Y%m%d}1200_"):
            url = f"{MIRROR}/{name}"
            _, version = _asset_parts(day, url)
            revision = tuple(map(int, version.split(".")))
            if revision[0] == major and (major == 1 or revision >= (2, 1, 1)):
                assets.append((revision, url))
    if assets:
        return max(assets)[1]
    if major == 2:
        # The corrected archive starts on 14 July 2025. FMI also carries
        # recent days before CDSE STAC indexes them; the reader verifies the asset.
        return f"{MIRROR}/c_gls_SWI1km_{day:%Y%m%d}1200_CEURO_SCATSAR_V2.1.1.nc"
    raise SourceError(f"No source asset in official CLMS catalogue for {day}")


def _prefix(dataset, origin, size, reader):
    info = dataset.id.get_chunk_info_by_coord(origin)
    props = dataset.id.get_create_plist()
    filters = [props.get_filter(i)[0] for i in range(props.get_nfilters())]
    deflate, shuffle = h5py.h5z.FILTER_DEFLATE, h5py.h5z.FILTER_SHUFFLE
    if (dataset.dtype != np.dtype("uint8") or filters not in ([deflate], [shuffle, deflate])
            or info.byte_offset is None or info.filter_mask != 0):
        return None
    decoder = zlib.decompressobj()
    prefix = bytearray()
    for position in range(0, info.size, PREFIX_BLOCK):
        length = min(PREFIX_BLOCK, info.size - position)
        compressed = reader.fetch(info.byte_offset + position, length)
        prefix.extend(decoder.decompress(compressed, size - len(prefix)))
        if len(prefix) == size:
            return prefix
    raise SourceError("Compressed chunk ended before the requested cells")


def _read_variable(dataset, cells, reader, full):
    if dataset.shape != (1, HEIGHT, WIDTH):
        raise SourceError(f"Unexpected shape for {dataset.name}")
    if dataset.chunks is None:
        return {cell: int(dataset[0, cell[1], cell[0]]) for cell in cells}
    _, height, width = dataset.chunks
    groups = {}
    for col, row in cells:
        key = (row // height * height, col // width * width)
        groups.setdefault(key, []).append((col, row))
    out = {}
    for (y, x), group in groups.items():
        positions = [(row - y) * width + col - x for col, row in group]
        prefix = None if full else _prefix(dataset, (0, y, x), max(positions) + 1, reader)
        if prefix is not None:
            out.update((cell, prefix[position]) for cell, position in zip(group, positions))
        else:
            values = dataset[0, y:y + height, x:x + width]
            out.update(((col, row), int(values[row - y, col - x])) for col, row in group)
    return out



def _attribute_text(value):
    return value.decode("ascii") if isinstance(value, bytes) else str(value)


def _observation_date(dataset):
    try:
        units = _attribute_text(dataset.attrs["units"])
        calendar = _attribute_text(dataset.attrs.get("calendar", "standard"))
        unit, separator, epoch = units.partition(" since ")
        seconds = {"days": 86400, "hours": 3600, "minutes": 60, "seconds": 1}
        if not separator or calendar not in {"standard", "gregorian", "proleptic_gregorian"}:
            raise ValueError("Unsupported time coordinate")
        origin = datetime.fromisoformat(epoch.strip().replace(" UTC", "+00:00"))
        point = origin + timedelta(seconds=float(dataset[0]) * seconds[unit])
        return (point.astimezone(UTC) if point.tzinfo is not None else point).date()
    except (KeyError, ValueError, TypeError, OverflowError, IndexError) as error:
        raise SourceError("Invalid CF time coordinate in CLMS NetCDF") from error


def _decode_values(name, dataset, values):
    attrs = dataset.attrs
    fill = int(np.asarray(attrs["_FillValue"]).item())
    scale = float(np.asarray(attrs.get("scale_factor", 1)).item())
    if name == "SSF":
        # V2.1.1 uses packed 2/4 for published classes 1/2. Unlike the
        # continuous bands, the flag_values list names the decoded classes.
        codes = set(attrs.get("flag_values", range(5))) - {fill}

        def category(value):
            decoded = value * scale
            return int(decoded) if value != fill and decoded in codes else None

        return {cell: category(value) for cell, value in values.items()}
    minimum, maximum = np.asarray(attrs.get("valid_range", (0, 200))).tolist()
    return {cell: value * scale if value != fill and minimum <= value <= maximum else None
            for cell, value in values.items()}


def fetch_cells(day, cells, url=None, full=False):
    """Download shared byte ranges once per daily file and per needed variable/chunk."""
    url = url or catalogue_asset(day)
    collection, version = _asset_parts(day, url)
    with RangeReader(url) as reader, h5py.File(reader, "r") as source:
        timestep = _observation_date(source["time"])
        if day != timestep:
            raise SourceError("NetCDF time does not match the source filename")
        columns = sorted({col for col, _ in cells})
        rows = sorted({row for _, row in cells})
        longitudes = source["lon"][:]
        latitudes = source["lat"][:]
        if not (
            longitudes.shape == (WIDTH,)
            and latitudes.shape == (HEIGHT,)
            and np.allclose(longitudes[columns], [grid_cell(col, 0)["longitude"] for col in columns], rtol=0, atol=1e-6)
            and np.allclose(latitudes[rows], [grid_cell(0, row)["latitude"] for row in rows], rtol=0, atol=1e-6)
        ):
            raise SourceError("Unexpected CLMS grid coordinates")
        readings = []
        for name in VARIABLES:
            dataset = source[name]
            values = _read_variable(dataset, cells, reader, full)
            readings.append(_decode_values(name, dataset, values))
        return {
            "day": day.isoformat(), "collection": collection, "version": version,
            "source_url": url, "etag": reader.etag, "network_bytes": reader.bytes,
            "range_requests": reader.requests, "source_bytes": reader.length,
            "observations": [(*cell, *(values[cell] for values in readings)) for cell in sorted(cells)],
        }
