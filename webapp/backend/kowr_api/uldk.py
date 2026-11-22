"""Parcel lookup in GUGiK ULDK (https://uldk.gugik.gov.pl/).

Geometry is requested in WGS84 (srid=4326). The area is computed on a local tangent plane of
the GRS80 ellipsoid around the parcel (meridian and prime-vertical radii of curvature at the
centroid latitude); for parcels of a few km this is accurate to well under 0.1 %.
"""

import json
import math
import re
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape

from kowr_api import parcel_index, uldk_transport
from kowr_api.uldk_transport import UldkError as UldkError

ULDK_URL = uldk_transport.URL
RESULT = "teryt,voivodeship,county,commune,region,parcel,geom_wkt"
TERYT_RE = re.compile(r"^\d{6}_\d\.\d{4}\.\S+$")
_RING_RE = re.compile(r"\(([^()]+)\)")
_POLY_RE = re.compile(r"\((\s*\([^()]+\)(?:\s*,\s*\([^()]+\))*\s*)\)")
_SEARCH_DEADLINE: ContextVar[float | None] = ContextVar("uldk_search_deadline", default=None)

_A = 6378137.0  # GRS80 semi-major axis [m]
_E2 = 0.00669438002290  # first eccentricity squared

Ring = list[tuple[float, float]]
Polygon = list[Ring]


@dataclass(frozen=True)
class Parcel:
    id: str
    number: str
    precinct: str
    commune: str
    county: str
    voivodeship: str
    polygons: list[Polygon]
    source_url: str = ULDK_URL

    @property
    def area_ha(self) -> float:
        return area_m2(self.polygons) / 1e4

    @property
    def centroid(self) -> tuple[float, float]:
        return centroid(self.polygons)

    def geometry(self) -> dict[str, object]:
        def ring(r: Ring) -> list[list[float]]:
            return [[round(x, 7), round(y, 7)] for x, y in r]

        if len(self.polygons) == 1:
            return {"type": "Polygon", "coordinates": [ring(r) for r in self.polygons[0]]}
        return {
            "type": "MultiPolygon",
            "coordinates": [[ring(r) for r in p] for p in self.polygons],
        }


def _fetch(params: dict[str, str]) -> list[str]:
    text = uldk_transport.fetch(params, deadline=_SEARCH_DEADLINE.get())
    return [line for line in text.strip().splitlines() if line.strip()]


def _rows(lines: list[str]) -> list[str]:
    """ULDK answers '0' (one result follows), 'n' (n results follow) or '-1 <message>'."""
    if not lines:
        raise UldkError("empty answer")
    head = lines[0].split()[0]
    try:
        status = int(head)
    except ValueError as e:
        raise UldkError(lines[0][:200]) from e
    if status < 0:
        return []
    rows = [line for line in lines[1:] if "|" in line]
    if not rows:
        raise UldkError("missing parcel records")
    return rows


def _parse_row(row: str) -> Parcel:
    parts = row.split("|")
    if len(parts) < 7:
        raise UldkError(f"unexpected row: {row[:120]}")
    teryt, voiv, county, commune, region, number, geom = parts[:7]
    return Parcel(
        id=teryt,
        number=number,
        precinct=region,
        commune=commune,
        county=county,
        voivodeship=voiv,
        polygons=parse_wkt(geom.split(";", 1)[-1]),
    )


def parse_wkt(wkt: str) -> list[Polygon]:
    """POLYGON / MULTIPOLYGON WKT -> list of polygons (rings of (lon, lat))."""
    body = wkt.strip()
    kind = body.split("(", 1)[0].strip().upper()
    if kind not in ("POLYGON", "MULTIPOLYGON"):
        raise UldkError(f"unsupported geometry {kind}")
    out: list[Polygon] = []
    for pm in _POLY_RE.finditer(body):
        rings: Polygon = []
        for rtxt in _RING_RE.findall(pm.group(1)):
            ring: Ring = []
            for pair in rtxt.split(","):
                try:
                    x, y = map(float, pair.split()[:2])
                except ValueError as exc:
                    raise UldkError("invalid geometry coordinates") from exc
                if not (-180 <= x <= 180 and -90 < y < 90):
                    raise UldkError("geometry coordinates outside WGS84")
                ring.append((x, y))
            if ring and ring[0] != ring[-1]:
                ring.append(ring[0])
            if len(ring) < 4:
                raise UldkError("geometry ring is too short")
            rings.append(ring)
        if rings:
            out.append(rings)
    if not out:
        raise UldkError("empty geometry")
    return out


def _local_xy(lon: float, lat: float, lon0: float, lat0: float) -> tuple[float, float]:
    phi = math.radians(lat0)
    w = math.sqrt(1 - _E2 * math.sin(phi) ** 2)
    m = _A * (1 - _E2) / w**3  # meridional radius of curvature
    n = _A / w  # prime vertical radius of curvature
    return (math.radians(lon - lon0) * n * math.cos(phi), math.radians(lat - lat0) * m)


def _ring_area(ring: list[tuple[float, float]]) -> float:
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False):
        s += x1 * y2 - x2 * y1
    return s / 2


def _ref(polys: list[Polygon]) -> tuple[float, float]:
    pts = [p for poly in polys for p in poly[0]]
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def area_m2(polys: list[Polygon]) -> float:
    lon0, lat0 = _ref(polys)
    total = 0.0
    for poly in polys:
        for k, ring in enumerate(poly):
            a = abs(_ring_area([_local_xy(x, y, lon0, lat0) for x, y in ring]))
            total += a if k == 0 else -a
    return total


def centroid(polys: list[Polygon]) -> tuple[float, float]:
    """Area-weighted centroid of the outer rings, (lon, lat)."""
    lon0, lat0 = _ref(polys)
    phi = math.radians(lat0)
    w = math.sqrt(1 - _E2 * math.sin(phi) ** 2)
    m, n = _A * (1 - _E2) / w**3, _A / w
    sx = sy = sa = 0.0
    for poly in polys:
        xy = [_local_xy(x, y, lon0, lat0) for x, y in poly[0]]
        for (x1, y1), (x2, y2) in zip(xy, xy[1:], strict=False):
            c = x1 * y2 - x2 * y1
            sx += (x1 + x2) * c
            sy += (y1 + y2) * c
            sa += c
    if abs(sa) < 1e-9:
        return (lon0, lat0)
    cx, cy = sx / (3 * sa), sy / (3 * sa)
    return (
        round(lon0 + math.degrees(cx / (n * math.cos(phi))), 7),
        round(lat0 + math.degrees(cy / m), 7),
    )


def _lookup_with_fallback(
    primary: Callable[[], Parcel | None],
    fallback: Callable[[], Parcel | None],
    reference: Callable[[], Parcel | None],
) -> Parcel | None:
    end = _SEARCH_DEADLINE.get() or time.monotonic() + uldk_transport.TIMEOUT_S
    primary_error = None
    for lookup, reserve in ((primary, 6.0), (fallback, 2.0), (reference, 0.0)):
        token = _SEARCH_DEADLINE.set(end - reserve)
        try:
            parcel = lookup()
            if parcel is not None:
                return parcel
        except UldkError as exc:
            if lookup is primary:
                primary_error = exc
            elif lookup is reference and primary_error is None:
                raise
        finally:
            _SEARCH_DEADLINE.reset(token)
    if primary_error is not None:
        raise primary_error
    return None


def by_id(parcel_id: str) -> Parcel | None:
    prepared = parcel_index.by_id(parcel_id)
    if prepared is not None:
        return prepared

    def primary() -> Parcel | None:
        rows = _rows(
            _fetch({"request": "GetParcelById", "id": parcel_id, "result": RESULT, "srid": "4326"})
        )
        if not rows:
            return None
        parcel = _parse_row(rows[0])
        if parcel.id != parcel_id:
            raise UldkError("ULDK returned a different parcel ID")
        return parcel

    return _lookup_with_fallback(
        primary, lambda: _egib_by_id(parcel_id), lambda: _egib_by_id(parcel_id, lpis=True)
    )


def at_point(lon: float, lat: float) -> Parcel | None:
    prepared = parcel_index.at_point(lon, lat)
    if prepared is not None:
        return prepared

    def primary() -> Parcel | None:
        rows = _rows(
            _fetch(
                {
                    "request": "GetParcelByXY",
                    "xy": f"{lon:.7f},{lat:.7f},4326",
                    "result": RESULT,
                    "srid": "4326",
                }
            )
        )
        return _parse_row(rows[0]) if rows else None

    return _lookup_with_fallback(
        primary, lambda: _egib_point(lon, lat), lambda: _egib_point(lon, lat, lpis=True)
    )


def _ring_location(ring: Ring, lon: float, lat: float) -> int:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False):
        if (x1, y1) != (x2, y2) and (
            min(x1, x2) <= lon <= max(x1, x2) and min(y1, y2) <= lat <= max(y1, y2)
        ):
            cross = (x2 - x1) * (lat - y1) - (y2 - y1) * (lon - x1)
            if abs(cross) <= math.hypot(x2 - x1, y2 - y1) * 1e-10:
                return 0
        if (y1 > lat) == (y2 > lat):
            continue
        crossing = x1 + (x2 - x1) * (lat - y1) / (y2 - y1)
        if lon < crossing:
            inside = not inside
    return 1 if inside else -1


def _contains(polygons: list[Polygon], lon: float, lat: float) -> bool:
    return any(
        polygon
        and _ring_location(polygon[0], lon, lat) == 1
        and all(_ring_location(hole, lon, lat) == -1 for hole in polygon[1:])
        for polygon in polygons
    )


_EGIB_CRS = "urn:ogc:def:crs:EPSG::4326"


def _egib_ring(points: list[list[float]], *, mercator: bool = False) -> Ring:
    ring = [(float(point[0]), float(point[1])) for point in points]
    if mercator:
        ring = [(math.degrees(x / _A), math.degrees(math.atan(math.sinh(y / _A)))) for x, y in ring]
    if (
        len(ring) < 4
        or ring[0] != ring[-1]
        or any(not (14 <= lon <= 24.5 and 49 <= lat <= 55) for lon, lat in ring)
        or abs(_ring_area(ring)) < 1e-14
    ):
        raise ValueError("Invalid EGiB geometry ring")
    return ring


def _feature_polygons(geometry: dict[str, Any], *, mercator: bool = False) -> list[Polygon]:
    if geometry["type"] == "Polygon":
        polygons = [geometry["coordinates"]]
    elif geometry["type"] == "MultiPolygon":
        polygons = geometry["coordinates"]
    else:
        raise ValueError("Unexpected EGiB geometry")
    if not polygons or any(not polygon for polygon in polygons):
        raise ValueError("Empty EGiB geometry")
    return [[_egib_ring(points, mercator=mercator) for points in polygon] for polygon in polygons]


def _egib_field(properties: dict[str, Any], key: str) -> str:
    value = properties.get(key)
    return value.strip() if isinstance(value, str) else ""


def _egib_parcel(feature: dict[str, Any], *, lpis: bool) -> Parcel:
    properties = feature["properties"]
    parcel_id = _egib_field(properties, "id_dz_ref" if lpis else "ID_DZIALKI")
    if not TERYT_RE.fullmatch(parcel_id):
        raise ValueError("Invalid EGiB parcel ID")
    return Parcel(
        id=parcel_id,
        number=_egib_field(properties, "nr_dz_ref" if lpis else "NUMER_DZIALKI")
        or parcel_id.split(".", 2)[-1],
        precinct=_egib_field(properties, "NAZWA_OBREBU"),
        commune=_egib_field(properties, "NAZWA_GMINY"),
        county="",
        voivodeship="",
        polygons=_feature_polygons(feature["geometry"], mercator=lpis),
        source_url=uldk_transport.LPIS_WFS_URL if lpis else uldk_transport.EGIB_WFS_URL,
    )


def _egib_parcels(query: dict[str, str], limit: int, *, lpis: bool) -> list[Parcel]:
    text = uldk_transport.fetch(
        {
            "SERVICE": "WFS",
            "VERSION": "2.0.0",
            "REQUEST": "GetFeature",
            "TYPENAMES": "lpis_public:dzialki_referencyjne" if lpis else "ms:dzialki",
            "OUTPUTFORMAT": "application/json",
            "SRSNAME": "EPSG:3857" if lpis else _EGIB_CRS,
            "COUNT": str(limit),
            **query,
        },
        deadline=_SEARCH_DEADLINE.get(),
        endpoint=uldk_transport.LPIS_WFS_URL if lpis else uldk_transport.EGIB_WFS_URL,
    )
    try:
        result = json.loads(text)
        features = result["features"]
        if result["type"] != "FeatureCollection" or not isinstance(features, list):
            raise ValueError("Invalid EGiB feature collection")
        crs = result.get("crs")
        if lpis:
            if not crs or crs["properties"]["name"] != "urn:ogc:def:crs:EPSG::3857":
                raise ValueError("Unexpected LPIS coordinate reference system")
        elif crs and crs["properties"]["name"] not in {
            "urn:ogc:def:crs:OGC:1.3:CRS84",
            "OGC:CRS84",
        }:
            raise ValueError("Unexpected EGiB coordinate reference system")
        # A filled or explicitly truncated page cannot establish uniqueness.
        matched = result.get("numberMatched")
        if len(features) >= limit or (isinstance(matched, int) and matched > len(features)):
            return []
        return [_egib_parcel(feature, lpis=lpis) for feature in features]
    except (AttributeError, KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
        raise UldkError("Invalid official EGiB response") from exc


def _egib_point(lon: float, lat: float, *, lpis: bool = False) -> Parcel | None:
    delta = 0.000015
    bbox = f"{lat - delta:.7f},{lon - delta:.7f},{lat + delta:.7f},{lon + delta:.7f},{_EGIB_CRS}"
    if lpis:
        bbox = (
            f"{lon - delta:.7f},{lat - delta:.7f},{lon + delta:.7f},{lat + delta:.7f},"
            "urn:ogc:def:crs:OGC::CRS84"
        )
    matching = [
        parcel
        for parcel in _egib_parcels({"BBOX": bbox}, limit=16 if lpis else 4, lpis=lpis)
        if _contains(parcel.polygons, lon, lat)
    ]
    return matching[0] if len(matching) == 1 else None


def _egib_by_id(parcel_id: str, *, lpis: bool = False) -> Parcel | None:
    if not TERYT_RE.fullmatch(parcel_id):
        return None
    field = "id_dz_ref" if lpis else "ID_DZIALKI"
    filter_xml = (
        '<fes:Filter xmlns:fes="http://www.opengis.net/fes/2.0">'
        f"<fes:PropertyIsEqualTo><fes:ValueReference>{field}</fes:ValueReference>"
        f"<fes:Literal>{escape(parcel_id)}</fes:Literal>"
        "</fes:PropertyIsEqualTo></fes:Filter>"
    )
    parcels = _egib_parcels({"FILTER": filter_xml}, limit=2, lpis=lpis)
    return parcels[0] if len(parcels) == 1 and parcels[0].id == parcel_id else None


def _by_name_number(query: str) -> list[Parcel]:
    rows = _rows(
        _fetch({"request": "GetParcelByIdOrNr", "id": query, "result": RESULT, "srid": "4326"})
    )
    return [_parse_row(r) for r in rows]


def _norm(s: str) -> str:
    return s.strip().lower().replace("powiat ", "")


class AmbiguousParcel(Exception):
    """Several parcels match a precinct name and number; the gmina is needed to choose."""

    def __init__(self, candidates: list[Parcel]) -> None:
        super().__init__(f"{len(candidates)} parcels match")
        self.candidates = candidates


def _name_windows(words: list[str]) -> list[tuple[str, list[str]]]:
    """Every contiguous run of words as the precinct name (longest first), the other words as
    gmina / powiat filters: 'Skalbmierz Zakrzów' and 'Zakrzów Skalbmierz' both work."""
    out = []
    for size in range(len(words), 0, -1):
        for i in range(len(words) - size + 1):
            out.append((" ".join(words[i : i + size]), words[:i] + words[i + size :]))
    return out


def search(q: str) -> Parcel | None:
    """Full TERYT id, or '<obręb> <numer>', optionally with the gmina or powiat name in any
    order ('Zakrzów Skalbmierz 271/2', 'Skalbmierz Zakrzów 271/2', 'Zakrzów, gm. Skalbmierz
    271/2'). Raises AmbiguousParcel when the name and number match parcels in several gminas."""
    deadline = _SEARCH_DEADLINE.set(time.monotonic() + uldk_transport.TIMEOUT_S)
    try:
        return _search(q)
    finally:
        _SEARCH_DEADLINE.reset(deadline)


def _search(q: str) -> Parcel | None:
    q = " ".join(q.replace(",", " ").split())
    if TERYT_RE.match(q):
        return by_id(q)
    tokens = [t for t in q.split() if t.lower() not in ("gm.", "gmina", "obręb", "obr.", "dz.")]
    if len(tokens) < 2:
        return None
    number, words = tokens[-1], tokens[:-1]
    for name, rest_words in _name_windows(words)[:6]:
        rest = [_norm(w) for w in rest_words]
        found = _by_name_number(f"{name} {number}")
        if not found:
            continue
        if rest:
            found = [
                p
                for p in found
                if all(
                    any(
                        _norm(field).startswith(w) for field in (p.commune, p.county, p.voivodeship)
                    )
                    for w in rest
                )
            ]
        if len(found) > 1:
            raise AmbiguousParcel(found)
        if found:
            return found[0]
    return None
