"""Bounded regional acquisition from GUGiK's integrated EGiB WFS."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

URL = "https://mapy.geoportal.gov.pl/wss/service/PZGIK/EGIB/WFS/UslugaZbiorcza"
PAGE_SIZE = 500
MAX_PAGES = 100
MAX_PAGE_BYTES = 16_000_000


@dataclass(frozen=True)
class Region:
    west: float
    south: float
    east: float
    north: float
    county_prefix: str
    county: str
    voivodeship: str


def read_regions(path: Path) -> list[Region]:
    specs = json.loads(path.read_text())
    if not isinstance(specs, list) or not specs:
        raise ValueError("Supply a JSON list of at least one WFS region")
    regions = [Region(**spec) for spec in specs]
    for r in regions:
        if not (
            all(math.isfinite(x) for x in (r.west, r.south, r.east, r.north))
            and r.west < r.east
            and r.south < r.north
        ):
            raise ValueError("WFS regions require ordered EPSG:2180 bounds")
        if not (
            len(r.county_prefix) == 4 and r.county_prefix.isdecimal() and r.county and r.voivodeship
        ):
            raise ValueError("Provide a four-digit county prefix and both administrative names")
    return regions


def _polygon_wkt(poly: list[Any]) -> str:
    return (
        "("
        + ",".join("(" + ",".join(f"{float(x)} {float(y)}" for x, y in ring) + ")" for ring in poly)
        + ")"
    )


def _as_row(feature: dict[str, Any], region: Region) -> str | None:
    fields = feature["properties"]
    parcel_id = fields["ID_DZIALKI"]
    if not parcel_id.startswith(region.county_prefix):
        return None
    polygon = feature["geometry"]
    kind = polygon["type"]
    if kind == "Polygon":
        wkt = "POLYGON" + _polygon_wkt(polygon["coordinates"])
    elif kind == "MultiPolygon":
        wkt = (
            "MULTIPOLYGON(" + ",".join(_polygon_wkt(poly) for poly in polygon["coordinates"]) + ")"
        )
    else:
        raise ValueError(f"Unexpected EGiB geometry for {parcel_id}: {kind}")
    values = (
        parcel_id,
        region.voivodeship,
        region.county,
        fields["NAZWA_GMINY"],
        fields["NAZWA_OBREBU"],
        fields["NUMER_DZIALKI"],
        f"SRID=4326;{wkt}",
    )
    if any(not isinstance(value, str) or "|" in value for value in values):
        raise ValueError(f"Invalid EGiB fields for {parcel_id}")
    return "|".join(values)


def _page(region: Region, start: int) -> list[dict[str, Any]]:
    # WFS 2.0 expresses EPSG:2180 BBOX in northing,easting order.
    bbox = f"{region.south},{region.west},{region.north},{region.east},urn:ogc:def:crs:EPSG::2180"
    query = urlencode(
        {
            "SERVICE": "WFS",
            "VERSION": "2.0.0",
            "REQUEST": "GetFeature",
            "TYPENAMES": "ms:dzialki",
            "OUTPUTFORMAT": "application/json",
            "SRSNAME": "urn:ogc:def:crs:EPSG::4326",
            "BBOX": bbox,
            "COUNT": PAGE_SIZE,
            "STARTINDEX": start,
        }
    )
    with urlopen(f"{URL}?{query}", timeout=20) as response:
        body = response.read(MAX_PAGE_BYTES + 1)
    if len(body) > MAX_PAGE_BYTES:
        raise ValueError("WFS page exceeded the byte limit, use a smaller region")
    result = json.loads(body)
    features = result.get("features")
    if result.get("type") != "FeatureCollection" or not isinstance(features, list):
        raise ValueError("Expected an EGiB FeatureCollection")
    crs = result.get("crs", {}).get("properties", {}).get("name")
    if crs not in (None, "urn:ogc:def:crs:OGC:1.3:CRS84", "OGC:CRS84"):
        raise ValueError(f"Unexpected geometry CRS or axis order: {crs}")
    return features


def fetch(regions: list[Region]) -> list[str]:
    rows: dict[str, str] = {}
    for region in regions:
        seen_pages: set[tuple[str, ...]] = set()
        for ix in range(MAX_PAGES):
            page = _page(region, ix * PAGE_SIZE)
            identifiers = tuple(str(feature["properties"]["ID_DZIALKI"]) for feature in page)
            if identifiers in seen_pages:
                raise ValueError("WFS ignored pagination, narrow the region")
            seen_pages.add(identifiers)
            for feature in page:
                row = _as_row(feature, region)
                if row is None:
                    continue
                parcel_id = row.split("|", 1)[0]
                if rows.setdefault(parcel_id, row) != row:
                    raise ValueError(f"Conflicting records for {parcel_id}")
            if len(page) < PAGE_SIZE:
                break
        else:
            raise ValueError("WFS exceeded the page cap, use a smaller region")
    return list(rows.values())
