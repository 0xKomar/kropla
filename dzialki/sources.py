"""Clients for the public data sources, with an on-disk cache.

All network calls go through `cached_get`, so re-running the pipeline is
cheap and respects the rate limits (BDL: 100 req / 15 min anonymous,
SoilGrids: fair-use ~5 req / min).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import threading
import time
import zipfile
from pathlib import Path

import requests
from shapely import wkt

from webapp.backend.kowr_api import uldk_transport

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
CACHE.mkdir(parents=True, exist_ok=True)

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "dzialki-research/0.1"

_last_call: dict[str, float] = {}
_host_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _throttle(host: str, min_interval: float, deadline: float | None = None) -> None:
    """Keep min_interval between calls to one host (thread-safe: callers queue per host)."""
    with _locks_guard:
        lock = _host_locks.setdefault(host, threading.Lock())
    with lock:
        now = time.monotonic()
        wait = max(0.0, _last_call.get(host, 0) + min_interval - now)
        if deadline is not None and now + wait >= deadline:
            raise TimeoutError("Source request budget exhausted")
        if wait:
            time.sleep(wait)
        _last_call[host] = time.monotonic()


def cache_path(url: str, params: dict | None = None) -> Path:
    key = hashlib.sha1((url + json.dumps(params or {}, sort_keys=True)).encode()).hexdigest()
    return CACHE / key


def _decode(r) -> str:
    """Text of a fresh answer, decoded like a cached one. Without a charset in Content-Type, requests
    falls back to ISO-8859-1 for text/*: the UTF-8 soil-map WMS then turned 'płi' into 'pÅ\x82i' on the
    FIRST (uncached) query only, and the texture was read as sand."""
    ctype = (r.headers.get("Content-Type") or "").lower()
    if "charset=" in ctype and r.encoding:
        return r.content.decode(r.encoding, errors="replace")
    return r.content.decode("utf-8", errors="replace")


def cached_get(url: str, params: dict | None = None, *, binary=False,
               min_interval=0.2, retries=6, timeout=60.0, backoff=15.0, validate=None,
               deadline: float | None = None, transport=None) -> bytes | str:
    """GET with a disk cache. ``validate(bytes) -> bool``: a cached or fresh answer that fails it
    is not trusted - refetched (a few quick retries) and never cached; the last answer is returned."""
    path = cache_path(url, params)
    if path.exists():
        data = path.read_bytes()
        if validate is None or validate(data):
            return data if binary else data.decode("utf-8")
        path.unlink()
    host = requests.utils.urlparse(url).netloc
    delay = backoff
    bad = None
    for attempt in range(retries):
        _throttle(host, min_interval, deadline)
        request_timeout = timeout
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Source request budget exhausted")
            connect, read = timeout if isinstance(timeout, tuple) else (timeout, timeout)
            request_timeout = min(connect, remaining / 2), min(read, remaining / 2)
        try:
            r = (transport or SESSION.get)(url, params=params, timeout=request_timeout)
        except requests.RequestException:
            if attempt < retries - 1:
                time.sleep(delay); delay *= 2
            continue
        if r.status_code == 200 and b"Przekroczono limit" not in r.content[:300]:
            if validate is not None and not validate(r.content):
                bad = r                      # intermittent junk answer: retry soon, don't cache
                time.sleep(1.0 + attempt)
                continue
            tmp = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
            tmp.write_bytes(r.content)
            tmp.replace(path)                     # atomic: parallel readers never see half a file
            return r.content if binary else _decode(r)
        if r.status_code in (429, 500, 502, 503, 504) or b"Przekroczono limit" in r.content[:300]:
            if attempt < retries - 1:
                time.sleep(delay); delay = min(delay * 2, 300)
            continue
        r.raise_for_status()
    if bad is not None:
        return bad.content if binary else _decode(bad)
    raise RuntimeError(f"giving up on {url} {params}")


# ---------------------------------------------------------------- ULDK (GUGiK)
ULDK = uldk_transport.URL


# GUGiK services sometimes answer with status 0 plus a junk WKB point at (90, 90) instead of data
GUGIK_JUNK = uldk_transport.GUGIK_JUNK


def not_junk(raw: bytes) -> bool:
    return GUGIK_JUNK not in raw[:400]


def _uldk(params: dict) -> list[str]:
    key = hashlib.sha1((ULDK + json.dumps(params, sort_keys=True)).encode()).hexdigest()
    path = CACHE / key
    txt = None
    cached_ok = False
    if path.exists() and path.stat().st_size <= uldk_transport.MAX_BYTES:
        cached = path.read_bytes()
        if not_junk(cached):
            cached_ok = True
            txt = cached.decode("utf-8", errors="replace")
    if txt is None:
        _throttle("uldk.gugik.gov.pl", 0.15)
        txt = uldk_transport.fetch(params)
    lines = [line for line in txt.strip().splitlines() if line.strip()]
    if not lines or not lines[0].split()[0].lstrip("-").isdigit():
        raise uldk_transport.UldkError("invalid ULDK status")
    if lines[0].strip() != "0":
        return []
    rows = lines[1:]
    columns = len(str(params.get("result", "")).split(","))
    if not rows or any(len(row.split("|")) < columns for row in rows):
        raise uldk_transport.UldkError("invalid ULDK parcel record")
    tmp = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
    if not cached_ok:
        tmp.write_text(txt, encoding="utf-8")
        tmp.replace(path)
    return rows


def commune_geometry(commune_id: str):
    rows = _uldk({"request": "GetCommuneById", "id": commune_id,
                  "result": "geom_wkt,name", "srid": "2180"})
    if not rows:
        raise ValueError(f"ULDK: commune {commune_id} not found")
    geom_txt, name = rows[0].split("|")[:2]
    return wkt.loads(geom_txt.split(";", 1)[1]), name


_ULDK_DOWN = False


def parcel_at(x: float, y: float):
    """Parcel (id, polygon in EPSG:2180) containing point x,y (EPSG:2180). ULDK first; when ULDK is
    down or blocked (junk answers), the official EGiB WFS (mapy.geoportal.gov.pl), as the web app."""
    global _ULDK_DOWN
    if not _ULDK_DOWN:
        try:
            rows = _uldk({"request": "GetParcelByXY", "xy": f"{x:.1f},{y:.1f},2180",
                          "result": "teryt,geom_wkt", "srid": "2180"})
            if not rows:
                return None
            pid, geom_txt = rows[0].split("|")[:2]
            return pid, wkt.loads(geom_txt.split(";", 1)[1])
        except uldk_transport.UldkError:
            _ULDK_DOWN = True
            print("  ULDK unavailable -> EGiB WFS for parcels", flush=True)
    return egib_parcel_at(x, y)


def egib_parcel_at(x: float, y: float):
    """Parcel at an EPSG:2180 point from the EGiB WFS (kowr_api.uldk), polygon back in EPSG:2180."""
    import sys
    from pyproj import Transformer
    from shapely.geometry import MultiPolygon, Polygon
    backend = str(Path(__file__).resolve().parent.parent / "webapp" / "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    from kowr_api import uldk as kuldk
    to_wgs = Transformer.from_crs(2180, 4326, always_xy=True)
    to_pl = Transformer.from_crs(4326, 2180, always_xy=True)
    lon, lat = to_wgs.transform(x, y)
    _throttle("mapy.geoportal.gov.pl", 0.3)
    try:
        p = kuldk._egib_point(lon, lat)
    except Exception:
        return None
    if p is None:
        return None
    polys = []
    for poly in p.polygons:
        rings = [[to_pl.transform(lo, la) for lo, la in ring] for ring in poly]
        polys.append(Polygon(rings[0], rings[1:]))
    g = polys[0] if len(polys) == 1 else MultiPolygon(polys)
    return p.id, g.buffer(0)


# ------------------------------------------------- Soil-agricultural map (WMS)
SOIL_WMS = ("https://mapy.geoportal.gov.pl/wss/service/pub/guest/"
            "MapaGlebowoRolnicza/MapServer/WMSServer")


def soil_at(x: float, y: float, *, retries: int = 6, timeout: float | tuple[float, float] = 60.0) -> dict | None:
    """Attributes of the 1:5000 soil-map contour at x,y (EPSG:2180).

    WMS 1.3.0 with EPSG:2180 uses northing-first axis order, hence y,x."""
    h = 10
    params = {"SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetFeatureInfo",
              "LAYERS": "0", "QUERY_LAYERS": "0", "CRS": "EPSG:2180", "STYLES": "",
              "BBOX": f"{y-h},{x-h},{y+h},{x+h}", "WIDTH": 21, "HEIGHT": 21,
              "I": 10, "J": 10, "INFO_FORMAT": "text/xml"}
    txt = cached_get(SOIL_WMS, params, min_interval=0.15, retries=retries, timeout=timeout)
    import xml.etree.ElementTree as ET
    root = ET.fromstring(txt)
    for el in root.iter():
        if el.tag.endswith("FIELDS"):
            a = el.attrib
            nul = lambda v: None if v in (None, "Null", "missing", "") else v
            # PODLOZE1..5 = texture by depth slot (0-25, 25-50, 50-100, 100-150, >150 cm);
            # MIAZSZOSC1..5 = depth markers ('.' shallow / ':' deep underlay)
            return {"kompleks": nul(a.get("KOMPLEKS")), "typ": nul(a.get("TYPPODTYP")),
                    "podloze": nul(a.get("PODLOZE1")),
                    "textures": [nul(a.get(f"PODLOZE{i}")) for i in range(1, 6)],
                    "markers": [nul(a.get(f"MIAZSZOSC{i}")) for i in range(1, 6)]}
    return None


# ------------------------------------------------------------ SoilGrids (ISRIC)
SOILGRIDS = "https://rest.isric.org/soilgrids/v2.0/properties/query"
SG_DEPTHS = [("0-5cm", 50), ("5-15cm", 100), ("15-30cm", 150),
             ("30-60cm", 300), ("60-100cm", 400)]


def soilgrids_awc(lon: float, lat: float, *, retries: int = 6, timeout: float | tuple[float, float] = 60.0) -> dict | None:
    """Plant-available water (mm) in 0-100 cm, from water content at
    field capacity (33 kPa) minus wilting point (1500 kPa), plus texture."""
    lon_r, lat_r = round(lon / 0.002) * 0.002, round(lat / 0.002) * 0.002  # ~250 m cell
    params = {"lon": f"{lon_r:.4f}", "lat": f"{lat_r:.4f}", "value": "mean",
              "property": ["wv0033", "wv1500", "clay", "sand", "soc"],
              "depth": [d for d, _ in SG_DEPTHS]}
    txt = cached_get(SOILGRIDS, params, min_interval=12.5, retries=retries, timeout=timeout,
                     backoff=15.0 if retries > 1 else 0.0)
    layers = {l["name"]: {d["label"]: d["values"]["mean"] for d in l["depths"]}
              for l in json.loads(txt)["properties"]["layers"]}
    try:
        awc = sum((layers["wv0033"][d] - layers["wv1500"][d]) / 1000 * mm
                  for d, mm in SG_DEPTHS)
    except TypeError:  # nodata (water bodies, urban)
        return None
    return {"awc_mm": awc,
            "clay_pct": layers["clay"]["0-5cm"] / 10 if layers["clay"]["0-5cm"] else None,
            "sand_pct": layers["sand"]["0-5cm"] / 10 if layers["sand"]["0-5cm"] else None,
            "soc_gkg": layers["soc"]["0-5cm"] / 10 if layers["soc"]["0-5cm"] else None}


# --------------------------------------------------------------- IMGW synop
IMGW = ("https://danepubliczne.imgw.pl/data/dane_pomiarowo_obserwacyjne/"
        "dane_meteorologiczne/dobowe/synop/")


def imgw_daily(station: int, year: int):
    """Daily Tmax, Tmin, Tmean, precipitation for an IMGW synoptic station."""
    import pandas as pd
    raw = cached_get(f"{IMGW}{year}/{year}_{station}_s.zip", binary=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = [n for n in z.namelist() if n.startswith("s_d_") and "_t_" not in n][0]
        df = pd.read_csv(z.open(name), header=None, encoding="cp1250")
    df = df.iloc[:, [0, 1, 2, 3, 4, 5, 7, 9, 13]]
    df.columns = ["code", "station", "y", "m", "d", "tmax", "tmin", "tmean", "precip"]
    df["date"] = pd.to_datetime(dict(year=df.y, month=df.m, day=df.d))
    df["precip"] = df["precip"].fillna(0.0)
    return df[["date", "tmax", "tmin", "tmean", "precip"]].set_index("date")


# ------------------------------------------------------------------ GUS BDL
BDL = "https://bdl.stat.gov.pl/api/v1/"


# BDL attrId codes meaning "no value" (not available / confidential / not yet / changed units);
# BDL still reports val=0 for them, which must not be read as a real zero.
BDL_UNAVAILABLE = {4, 14, 15, 50, 91}


def bdl_values(unit_id: str, var_id: int, keep_unavailable: bool = False) -> dict[int, float]:
    """Yearly values of a BDL variable for a unit. Values flagged as unavailable
    (attrId 4/14/15/50/91, reported as 0) are dropped unless keep_unavailable."""
    txt = cached_get(f"{BDL}data/by-unit/{unit_id}",
                     {"var-id": var_id, "format": "json"}, min_interval=1.0)
    res = json.loads(txt).get("results", [])
    return {int(v["year"]): v["val"] for r in res for v in r["values"]
            if keep_unavailable or v.get("attrId") not in BDL_UNAVAILABLE} if res else {}


def bdl_unit(unit_id: str) -> dict:
    return json.loads(cached_get(f"{BDL}units/{unit_id}", {"format": "json"}, min_interval=1.0))


def bdl_ancestor(unit_id: str, level: int) -> str:
    u = bdl_unit(unit_id)
    while u["level"] > level:
        u = bdl_unit(u["parentId"])
    return u["id"]
