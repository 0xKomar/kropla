"""Discover only the versioned NMT region manifests intersecting a report window."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import re
from pathlib import Path

import httpx
from shapely import union_all
from shapely.geometry import box, shape

from . import nmt_cog, terrain

ENCODING = "nmt-float32-cog-catalog-v1"
NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")
MAX_CATALOG_BYTES = 2 * 1024**2
MAX_REGION_BYTES = 4 * 1024**2
MAX_REGIONS_PER_QUERY = 8


def _region_bounds(value):
    west, south, east, north = value
    if not all(map(math.isfinite, value)) or west >= east or south >= north:
        raise ValueError("Invalid native NMT region bounds")
    return box(west, south, east, north)


def _read_local(path: Path, max_bytes: int) -> bytes:
    with path.open("rb") as source:
        data = source.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"Native NMT metadata exceeds its byte budget: {path.name}")
    return data


def publish_catalog(root: Path) -> Path:
    """Check the local immutable objects, then atomically write the release catalogue."""
    catalog = root / "catalog.json"
    if catalog.exists():
        raise ValueError("Publish an updated COG catalogue under a new versioned root")
    regions = {}
    for path in sorted(root.iterdir()):
        index = path / "index.json"
        if not index.is_file():
            continue
        if not NAME.fullmatch(path.name):
            raise ValueError(f"Unsupported region directory name: {path.name}")
        contents = _read_local(index, MAX_REGION_BYTES)
        region = json.loads(contents)
        if region.get("encoding") != nmt_cog.ENCODING or region.get("version") != 1:
            raise ValueError(f"Unsupported region manifest: {path.name}")
        bounds = region["bounds"]
        _region_bounds(bounds)
        for sheet in region["sheets"]:
            file = path / nmt_cog._object_name(sheet)
            if (
                file.stat().st_size != sheet["cog_bytes"]
                or nmt_cog._digest(file) != sheet["cog_sha256"]
            ):
                raise ValueError(
                    f"Native NMT object failed the publication checksum: {file.name}"
                )
            if "gzip_sha256" in sheet:
                from . import nmt_gzip

                packed = path / nmt_gzip._name(sheet)
                if (
                    packed.stat().st_size != sheet["gzip_bytes"]
                    or nmt_cog._digest(packed) != sheet["gzip_sha256"]
                ):
                    raise ValueError(f"Native gzip object failed the publication checksum: {packed.name}")
        regions[path.name] = {
            "bounds": bounds,
            "bytes": len(contents),
            "sha256": hashlib.sha256(contents).hexdigest(),
        }
    if not regions:
        raise ValueError("Prepare at least one validated COG region before publication")
    contents = json.dumps(
        {"encoding": ENCODING, "regions": regions}, separators=(",", ":")
    ).encode()
    if len(contents) > MAX_CATALOG_BYTES:
        raise ValueError("Native NMT catalogue exceeds its byte budget")
    terrain._replace_file(catalog, lambda file: file.write(contents))
    return catalog


async def _download_metadata(client, url, limit):
    contents = bytearray()
    async with client.stream(
        "GET", url, headers={"Accept-Encoding": "identity"}
    ) as response:
        response.raise_for_status()
        async for chunk in response.aiter_bytes():
            if len(contents) + len(chunk) > limit:
                raise ValueError("Native NMT metadata exceeded its byte budget")
            contents.extend(chunk)
    return contents


async def _load_catalogue(origin):
    async with (
        asyncio.timeout(6),
        httpx.AsyncClient(timeout=httpx.Timeout(4, connect=3)) as client,
    ):
        return await _download_metadata(
            client, f"{origin}/catalog.json", MAX_CATALOG_BYTES
        )


async def _load_manifests(origin: str, regions: dict):
    async with (
        asyncio.timeout(6),
        httpx.AsyncClient(timeout=httpx.Timeout(4, connect=3)) as client,
    ):

        async def load(name, entry):
            size = entry["bytes"]
            if type(size) is not int or not 0 < size <= MAX_REGION_BYTES:
                raise ValueError(f"Invalid native NMT region manifest size: {name}")
            url = f"{origin}/{name}/index.json"
            contents = await _download_metadata(client, url, size)
            if (
                len(contents) != size
                or hashlib.sha256(contents).hexdigest() != entry["sha256"]
            ):
                raise ValueError(
                    f"Native NMT region failed its manifest checksum: {name}"
                )
            manifest = json.loads(contents)
            if (
                manifest.get("encoding") != nmt_cog.ENCODING
                or manifest.get("version") != 1
                or manifest.get("bounds") != entry["bounds"]
            ):
                raise ValueError(
                    f"Native NMT region does not match the catalogue: {name}"
                )
            return f"{origin}/{name}", manifest

        responses = await asyncio.gather(
            *(load(name, entry) for name, entry in regions.items()),
            return_exceptions=True,
        )
    for result in responses:
        if isinstance(result, BaseException):
            raise result
    return responses


def load_window(area, catalogue: Path | None, base_url: str, *, edge_sources=None):
    origin = nmt_cog.validate_base(base_url)
    try:
        contents = (
            _read_local(catalogue, MAX_CATALOG_BYTES)
            if catalogue is not None
            else asyncio.run(_load_catalogue(origin))
        )
    except (httpx.HTTPError, TimeoutError) as error:
        raise nmt_cog.CogSourceError(
            "Native NMT catalogue could not be retrieved"
        ) from error
    catalogue_data = json.loads(contents)
    if catalogue_data.get("encoding") != ENCODING:
        raise ValueError("Invalid native NMT region catalogue")
    window = box(*area)
    regions = {}
    footprints = []
    for name, entry in catalogue_data["regions"].items():
        if not NAME.fullmatch(name):
            raise ValueError("Invalid native NMT catalogue region name")
        footprint = _region_bounds(entry["bounds"])
        if footprint.covers(window):
            # Preserve a whole region's native ordering whenever it covers the request.
            regions, footprints = {name: entry}, [footprint]
            break
        if footprint.intersection(window).area > 0:
            regions[name] = entry
            footprints.append(footprint)
    if not regions or len(regions) > MAX_REGIONS_PER_QUERY:
        return None
    crosses_boundary = not union_all(footprints).covers(window)
    if crosses_boundary and edge_sources is None:
        return None
    try:
        manifests = asyncio.run(_load_manifests(origin, regions))
    except (httpx.HTTPError, TimeoutError) as error:
        raise nmt_cog.CogSourceError(
            "Native NMT region could not be retrieved"
        ) from error

    sources = {}
    selected_by_region = []
    for url, manifest in manifests:
        selected = []
        for sheet in manifest["sheets"]:
            if not nmt_cog._is_native_1m(sheet) or not shape(
                sheet["geometry"]
            ).intersects(window):
                continue
            key = sheet["url_do_pobrania"]
            previous = sources.setdefault(key, (sheet, url))
            if (previous[0] | {"archive_fallback": None}) != (sheet | {"archive_fallback": None}):
                raise nmt_cog.CogSourceError(
                    "Conflicting versions of the same native NMT object"
                )
            selected.append(sheet)
        selected_by_region.append(sorted(selected, key=terrain._sheet_rank))
    if crosses_boundary:
        # A region certifies only its own extent. Beyond it, match each preferred WFS
        # source for the whole window before serving pixels from the full-sheet COGs.
        inputs = []
        for primary in edge_sources():
            item = sources.get(primary["url_do_pobrania"])
            if item is None:
                return None
            sheet, url = item
            metadata = ("godlo", "year", "uklad_xy", "uklad_h", "char_przestrz", "zrodlo_danych", "blad_sr_wys")
            if (any(sheet.get(key) != primary.get(key) for key in metadata)
                    or not shape(sheet["geometry"]).equals(shape(primary["geometry"]))):
                return None
            inputs.append(({k: v for k, v in sheet.items() if k != "archive_fallback"}, url))
        return nmt_cog.assemble_window(area, inputs)
    ranked = sorted((sheet for sheet, _ in sources.values()), key=terrain._sheet_rank)
    best = {sheet["url_do_pobrania"] for sheet in ranked}
    orders = {
        tuple(
            sheet["url_do_pobrania"]
            for sheet in selected
            if sheet["url_do_pobrania"] in best
        )
        for selected in selected_by_region
        if best.issubset({sheet["url_do_pobrania"] for sheet in selected})
    }
    if len(orders) == 1:
        return nmt_cog.assemble_window(area, [sources[key] for key in orders.pop()])
    return nmt_cog.assemble_window(
        area,
        [sources[sheet["url_do_pobrania"]] for sheet in ranked],
        check_ties=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "root", type=Path, help="Versioned directory of exported regional COGs"
    )
    print(publish_catalog(parser.parse_args().root))


if __name__ == "__main__":
    main()
