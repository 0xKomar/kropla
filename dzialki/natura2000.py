"""Natura 2000 sites intersecting a parcel (GDOŚ WFS, EPSG:2180).

Service: https://sdi.gdos.gov.pl/wfs (GeoServer, WFS 2.0.0)
  * GDOS:ObszarySpecjalnejOchrony - OSO, Special Protection Areas (birds directive, PLB...)
  * GDOS:SpecjalneObszaryOchrony  - SOO, Special Areas of Conservation (habitats directive, PLH...)

Axis order: with the short ``EPSG:2180`` form GeoServer reads the BBOX and writes GeoJSON
coordinates as x=easting, y=northing - the same order shapely geometries from ULDK use
(the ``urn:ogc:def:crs:EPSG::2180`` form would flip them). The bbox query returns whole site
polygons; the exact intersection with the parcel is checked locally.

``check(geom)`` never raises. Its result is the raw-analysis contract consumed by the web
backend under ``raw["natura2000"]``::

    {"checked": bool, "in_site": bool, "sites": [{"code", "name", "kind": "OSO"|"SOO"}],
     "source": "GDOŚ WFS sdi.gdos.gov.pl", "error": str | None}
"""
from __future__ import annotations

import json
import time

from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from . import sources

URL = "https://sdi.gdos.gov.pl/wfs"
SOURCE = "GDOŚ WFS sdi.gdos.gov.pl"
LAYERS = (
    ("GDOS:ObszarySpecjalnejOchrony", "OSO"),
    ("GDOS:SpecjalneObszaryOchrony", "SOO"),
)
TIMEOUT_S = (3.0, 8.0)  # connect, read [s]
RETRIES = 2
BUDGET_S = 12.0  # whole check (both layers); the report must not wait on a slow GDOŚ
MAX_FEATURES = 100
# A site counts only when it shares real area with the parcel. Touching boundaries or a sliver
# from digitising differences (shapely ``intersects`` is true for both) must not exclude a parcel.
MIN_OVERLAP_M2 = 1.0


def _is_feature_collection(raw: bytes) -> bool:
    """GeoServer reports errors as an XML ExceptionReport with HTTP 200: never cache those."""
    try:
        data = json.loads(raw)
    except ValueError:
        return False
    return isinstance(data, dict) and isinstance(data.get("features"), list)


def _params(layer: str, bounds: tuple[float, float, float, float]) -> dict:
    minx, miny, maxx, maxy = (round(v, 1) for v in bounds)
    return {
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeNames": layer,
        "outputFormat": "application/json",
        "srsName": "EPSG:2180",
        "bbox": f"{minx},{miny},{maxx},{maxy},EPSG:2180",
        "count": str(MAX_FEATURES),
    }


def _features(
    layer: str, bounds: tuple[float, float, float, float], deadline: float | None = None
) -> list[dict]:
    raw = sources.cached_get(
        URL, _params(layer, bounds), binary=True, timeout=TIMEOUT_S, retries=RETRIES,
        backoff=2.0, validate=_is_feature_collection, deadline=deadline,
    )
    if not _is_feature_collection(raw):
        raise ValueError(f"{layer}: response is not a GeoJSON FeatureCollection")
    return json.loads(raw)["features"]


def sites_in(geom: BaseGeometry, features: list[dict], kind: str) -> list[dict]:
    """Sites from one layer that share real area with the parcel (not only its bbox or edge)."""
    out = []
    for feature in features:
        props = feature.get("properties") or {}
        geometry = feature.get("geometry")
        if not geometry:
            continue
        site = shape(geometry)
        if not site.is_valid:
            site = site.buffer(0)
        if site.intersects(geom) and site.intersection(geom).area > MIN_OVERLAP_M2:
            out.append({"code": str(props.get("kod") or ""), "name": str(props.get("nazwa") or ""),
                        "kind": kind})
    return out


def unchecked(error: str) -> dict:
    return {"checked": False, "in_site": False, "sites": [], "source": SOURCE, "error": error}


def check(geom: BaseGeometry) -> dict:
    """Natura 2000 sites intersecting the parcel polygon (EPSG:2180)."""
    if geom is None or geom.is_empty:
        return unchecked("empty parcel geometry")
    sites: list[dict] = []
    deadline = time.monotonic() + BUDGET_S
    try:
        for layer, kind in LAYERS:
            sites.extend(sites_in(geom, _features(layer, geom.bounds, deadline), kind))
    except Exception as exc:  # noqa: BLE001 - network, HTTP, JSON or geometry errors: report, never fail
        return unchecked(f"{type(exc).__name__}: {exc}"[:300])
    unique = {(s["kind"], s["code"]): s for s in sites}
    ordered = sorted(unique.values(), key=lambda s: (s["kind"], s["code"]))
    return {"checked": True, "in_site": bool(ordered), "sites": ordered, "source": SOURCE,
            "error": None}
