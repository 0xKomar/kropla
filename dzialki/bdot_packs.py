"""Read immutable 5 km BDOT packs, preserving exact class/feature geometry."""

from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import math
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from shapely import from_wkb
from shapely.errors import GEOSException

from .bdot_index import PreparedBdotUnavailable

ENV = "PARCELS_BDOT_PACKS"
GRID_M = 5_000
PARTITION_CELLS = 10
SCHEMA = 1
MAX_PACK = 12 * 1024**2
MAX_DECODED = 64 * 1024**2
MAX_MANIFEST = 4 * 1024**2
MAX_QUERY_TILES = 16
SOURCE_URL = "https://www.geoportal.gov.pl/aktualnosci/nowy-sposob-udostepniania-danych-bdot10k-w-geoportalu/"


def tile_name(x: int, y: int) -> str:
    return f"{x}_{y}"


def partition_key(name: str) -> str:
    x, y = map(int, name.split("_"))
    return tile_name(x // PARTITION_CELLS, y // PARTITION_CELLS)


def tile_keys(bounds: tuple[float, float, float, float]) -> list[str]:
    west, south, east, north = bounds
    if not all(map(math.isfinite, bounds)) or west > east or south > north:
        raise ValueError("Invalid EPSG:2180 BDOT window")
    x, y = math.floor(west / GRID_M), math.floor(south / GRID_M)
    # An exporter includes features touching the closed tile edges. A window
    # that ends exactly at an edge therefore needs no tile on its far side.
    right = max(x, math.ceil(east / GRID_M) - 1)
    top = max(y, math.ceil(north / GRID_M) - 1)
    if (right - x + 1) * (top - y + 1) > MAX_QUERY_TILES:
        raise ValueError("BDOT window crosses too many static packs")
    return [tile_name(i, j) for i in range(x, right + 1) for j in range(y, top + 1)]


def _read(source: str, name: str, limit: int) -> bytes:
    parsed = urlsplit(source)
    if "://" in source:
        local_http = parsed.scheme == "http" and parsed.hostname in {
            "127.0.0.1",
            "::1",
            "localhost",
        }
        if (
            not (parsed.scheme == "https" or local_http)
            or parsed.username
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("BDOT packs require a versioned HTTPS or localhost URL")
        base = source.rstrip("/") + "/"
        url = urljoin(base, name)
        request = Request(url, headers={"Accept-Encoding": "identity"})
        with urlopen(request, timeout=5) as response:
            if response.geturl() != url or response.status != 200:
                raise ValueError("Unexpected transfer of static BDOT data")
            data = response.read(limit + 1)
    else:
        with (Path(source) / name).open("rb") as response:
            data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Static BDOT data exceeded its byte budget")
    return data


def _decode(source: str, edition: str, key: str, prefix: str, meta: dict):
    size = meta["bytes"]
    if type(size) is not int or not 0 < size <= MAX_PACK:
        raise ValueError(f"Invalid BDOT pack size for {key}")
    blob = _read(source, f"{prefix}tiles/{key}.json.gz", size)
    if len(blob) != size or hashlib.sha256(blob).hexdigest() != meta["sha256"]:
        raise ValueError(f"Static BDOT pack failed checksum: {key}")
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream:
        raw = stream.read(MAX_DECODED + 1)
    if len(raw) > MAX_DECODED:
        raise ValueError(f"Expanded BDOT pack exceeded its byte budget: {key}")
    data = json.loads(raw)
    if (
        data["edition"] != edition
        or data["tile"] != key
        or not isinstance(data["features"], list)
    ):
        raise ValueError(f"Unexpected BDOT tile metadata: {key}")
    if len(data["features"]) != meta["features"]:
        raise ValueError(f"BDOT feature count mismatch: {key}")
    return data["features"]


def _manifest(source, name, classes, expected=None):
    blob = _read(source, name, MAX_MANIFEST)
    if expected is not None and (
        len(blob) != expected["bytes"]
        or hashlib.sha256(blob).hexdigest() != expected["sha256"]
    ):
        raise ValueError(f"Static BDOT manifest failed checksum: {name}")
    manifest = json.loads(blob)
    if (
        manifest["schema"] != SCHEMA
        or manifest["grid_m"] != GRID_M
        or manifest["crs"] != "EPSG:2180"
        or set(manifest["classes"]) != set(classes)
        or manifest["source"] != SOURCE_URL
        or not manifest["edition"]
    ):
        raise ValueError("Unsupported or incomplete static BDOT manifest")
    return manifest


def _tile_metadata(source, manifest, classes, keys, pool):
    if "partitions" not in manifest:
        yield from ((key, "", manifest["tiles"].get(key)) for key in keys)
        return
    groups = {partition_key(key) for key in keys}

    def partition(group):
        prefix = f"partitions/{group}/"
        entry = manifest["partitions"].get(group)
        if entry is None:
            return group, prefix, {}
        block = _manifest(source, f"{prefix}manifest.json", classes, entry)
        if block["edition"] != manifest["edition"]:
            raise ValueError(f"Mixed BDOT tile editions: {group}")
        return group, prefix, block["tiles"]

    by_group = {
        group: (prefix, tiles) for group, prefix, tiles in pool.map(partition, groups)
    }
    for key in keys:
        prefix, tiles = by_group[partition_key(key)]
        yield key, prefix, tiles.get(key)


def search(source: str, classes: tuple[str, ...], window):
    """Load all intersecting packs. An absent tile is distinct from a verified empty tile."""
    try:
        manifest = _manifest(source, "manifest.json", classes)
        keys = tile_keys(window.bounds)
        with ThreadPoolExecutor(max_workers=4) as pool:
            files = list(_tile_metadata(source, manifest, classes, keys, pool))
            absent = [key for key, _, metadata in files if metadata is None]
            if absent:
                raise ValueError(f"Static BDOT does not cover {', '.join(absent)}")
            packs = list(
                pool.map(
                    lambda item: _decode(source, manifest["edition"], *item),
                    files,
                )
            )
        records = {}
        for features in packs:
            for id_, code, wkb, attrs in features:
                if (
                    type(id_) is not int
                    or id_ < 1
                    or code not in classes
                    or not isinstance(attrs, dict)
                ):
                    raise ValueError("Invalid static BDOT feature")
                previous = records.setdefault((id_, code), (wkb, attrs))
                if previous != (wkb, attrs):
                    raise ValueError("Conflicting duplicate BDOT feature")
        result = []
        for (_, code), (wkb, attrs) in sorted(records.items()):
            geometry = from_wkb(base64.b64decode(wkb, validate=True))
            if geometry.intersects(window):
                result.append((code, geometry, attrs))
        return result
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        EOFError,
        GEOSException,
        zlib.error,
    ) as exc:
        raise PreparedBdotUnavailable(f"Static BDOT10k unavailable: {exc}") from exc
