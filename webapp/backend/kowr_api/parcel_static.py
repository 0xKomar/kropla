"""Read verified EGiB geometry slices from a versioned static edition."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import math
import os
import re
import zlib
from http.client import HTTPException
from pathlib import Path
from time import monotonic
from typing import Any, TypedDict, cast
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ENV = "PARCELS_EGIB_PACKS"
ROOT_ENV = "PARCELS_STATIC_DATA_URL"
SCHEMA = 1
GRID_SCALE = 100
GRID_GROUP = 25
MAX_MANIFEST = 2 * 1024**2
MAX_PACK = 6 * 1024**2
MAX_EXPANDED = 24 * 1024**2
ID_PATTERN = re.compile(r"^(\d{6}_\d)\.(\d{4})\.\S+$")
ERRORS = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    AttributeError,
    EOFError,
    HTTPException,
    zlib.error,
)


class Descriptor(TypedDict):
    bytes: int
    sha256: str


class Catalog(TypedDict):
    schema: int
    crs: str
    grid_scale: int
    edition: str
    source: str
    groups: dict[str, Descriptor]


class GroupManifest(TypedDict):
    edition: str
    group: str
    packs: dict[str, Descriptor]


def source() -> str | None:
    local = os.environ.get(ENV)
    root = os.environ.get(ROOT_ENV)
    return local or (root.rstrip("/") + "/egib" if root else None)


def cell(lon: float, lat: float) -> tuple[int, int]:
    # Integer arithmetic at the same precision as the point lookup avoids
    # accidental rounding to the previous cell on mathematical grid lines.
    return round(lon * 10_000_000) // 100_000, round(lat * 10_000_000) // 100_000


def tile_key(x: int, y: int) -> str:
    return f"{x}_{y}"


def tile_group(x: int, y: int) -> str:
    return "p_" + tile_key(x // GRID_GROUP, y // GRID_GROUP)


def id_key(parcel_id: str) -> tuple[str, str] | None:
    match = ID_PATTERN.fullmatch(parcel_id)
    if match is None:
        return None
    district, precinct = match.groups()
    return "i_" + district[:4], district + "." + precinct


def _read(source_url: str, path: str, limit: int, deadline: float) -> bytes:
    if "://" not in source_url:
        with (Path(source_url) / path).open("rb") as file:
            blob = file.read(limit + 1)
    else:
        parsed = urlsplit(source_url)
        local = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if (
            not (parsed.scheme == "https" or local)
            or parsed.username
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Use versioned HTTPS or a loopback fixture for EGiB packs")
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError("Static EGiB request budget elapsed")
        url = source_url.rstrip("/") + "/" + path
        with urlopen(
            Request(url, headers={"Accept-Encoding": "identity"}), timeout=remaining
        ) as response:
            if response.geturl() != url or response.status != 200:
                raise ValueError("Unexpected EGiB static transfer")
            blob = response.read(limit + 1)
    if len(blob) > limit:
        raise ValueError("EGiB object exceeded its size limit")
    return blob


def _verified(
    source_url: str, path: str, limit: int, descriptor: Descriptor, deadline: float
) -> bytes:
    expected = descriptor["bytes"]
    if type(expected) is not int or not 0 < expected <= limit:
        raise ValueError("Invalid EGiB manifest size")
    blob = _read(source_url, path, expected, deadline)
    if len(blob) != expected or hashlib.sha256(blob).hexdigest() != descriptor["sha256"]:
        raise ValueError("EGiB manifest or pack checksum mismatch")
    return blob


class Edition:
    def __init__(self, source_url: str) -> None:
        self.source = source_url
        self.deadline = monotonic() + 3.0
        self.catalog = cast(
            Catalog, json.loads(_read(source_url, "manifest.json", MAX_MANIFEST, self.deadline))
        )
        if (
            self.catalog["schema"] != SCHEMA
            or self.catalog["crs"] != "EPSG:4326"
            or self.catalog["grid_scale"] != GRID_SCALE
            or not self.catalog["edition"]
            or not self.catalog["source"].startswith("https://")
        ):
            raise ValueError("Unsupported EGiB edition")

    def _pack(self, group: str, key: str) -> list[list[Any]]:
        descriptor = self.catalog["groups"].get(group)
        if descriptor is None:
            return []
        prefix = "groups/" + group
        manifest = cast(
            GroupManifest,
            json.loads(
                _verified(
                    self.source, prefix + "/manifest.json", MAX_MANIFEST, descriptor, self.deadline
                )
            ),
        )
        if manifest["edition"] != self.catalog["edition"] or manifest["group"] != group:
            raise ValueError("Mixed manifest edition")
        entry = manifest["packs"].get(key)
        if entry is None:
            return []
        blob = _verified(self.source, f"{prefix}/{key}.json.gz", MAX_PACK, entry, self.deadline)
        with gzip.GzipFile(fileobj=io.BytesIO(blob)) as packed:
            raw = packed.read(MAX_EXPANDED + 1)
        if len(raw) > MAX_EXPANDED:
            raise ValueError("Expanded EGiB pack exceeds the limit")
        data = json.loads(raw)
        if (
            data["edition"] != self.catalog["edition"]
            or data["group"] != group
            or data["key"] != key
            or not isinstance(data["rows"], list)
        ):
            raise ValueError("Mixed or malformed EGiB pack")
        return cast(list[list[Any]], data["rows"])

    def geometry(self, x: int, y: int) -> list[list[Any]]:
        return self._pack(tile_group(x, y), tile_key(x, y))

    def id_row(self, id_: str) -> str | None:
        keys = id_key(id_)
        if keys is None:
            return None
        matches = [pointer for candidate, *pointer in self._pack(*keys) if candidate == id_]
        if len(matches) != 1 or len(matches[0]) != 3:
            return None
        x, y, row_id = matches[0]
        if any(type(value) is not int for value in (x, y, row_id)):
            raise ValueError("Invalid EGiB geometry pointer")
        for candidate, _, payload in self.geometry(x, y):
            if (
                candidate == row_id
                and isinstance(payload, str)
                and payload.partition("|")[0] == id_
            ):
                return payload
        return None

    def point_rows(self, lon: float, lat: float) -> list[str]:
        if not (math.isfinite(lon) and math.isfinite(lat)):
            return []
        return [
            payload
            for _, (west, south, east, north), payload in self.geometry(*cell(lon, lat))
            if west <= lon <= east and south <= lat <= north and isinstance(payload, str)
        ]
