"""BDOT10k topographic objects around a parcel: roads, railways, ditches, streams,
water bodies, buildings, built-up areas and forests (GUGiK open data, EPSG:2180).

Data: one shapefile zip per powiat from
  https://opendata.geoportal.gov.pl/bdot10k/schemat2021/SHP/<woj>/<powiat>_SHP.zip
Only the ZIP members for the layers below are fetched when HTTP Range is supported.
The complete archive remains the fallback. Only features intersecting the analysis window
are returned.

The layers are turned into
  * an exclusion zone where no pond can go (buildings + safety distance, road and rail
    corridors, forests, existing water, built-up land),
  * watercourse lines that are "burnt" into the terrain model, so that simulated flow
    follows real ditches and passes road culverts instead of running along embankments,
  * candidate ditches for weirs (zastawki), which hold water back in the drainage network.
"""
from __future__ import annotations

import os
import threading
import zipfile
from pathlib import Path

import numpy as np
import requests
import shapefile
from shapely.geometry import box, shape
from shapely.ops import unary_union

from . import archive_cache, bdot_index, bdot_packs, bdot_ranges, sources

PREPARED_ENV = "PARCELS_BDOT_INDEX"
PACKS_ENV = bdot_packs.ENV
RAW = archive_cache.directory("bdot", sources.ROOT / "data" / "raw" / "bdot")
RAW.mkdir(parents=True, exist_ok=True)
URL = "https://opendata.geoportal.gov.pl/bdot10k/schemat2021/SHP/{woj}/{pow}_SHP.zip"

# layer code -> (kind, exclusion buffer around it [m], human label)
LAYERS = {
    "BUBD_A": ("building", 20.0, "budynek"),
    "PTZB_A": ("builtup", 0.0, "zabudowa"),
    "PTLZ_A": ("forest", 0.0, "las"),
    "PTWP_A": ("water", 5.0, "woda powierzchniowa"),
    "SKDR_L": ("road", 6.0, "droga"),
    "SKTR_L": ("rail", 15.0, "tor kolejowy"),
    "SWRM_L": ("ditch", 0.0, "rów melioracyjny"),
    "SWRS_L": ("stream", 0.0, "rzeka / strumień"),
    "SWKN_L": ("canal", 0.0, "kanał"),
}
WATERCOURSE = ("ditch", "stream", "canal")


_zip_locks: dict[str, threading.Lock] = {}
_zip_guard = threading.Lock()


def _powiat_lock(teryt_powiat: str) -> threading.Lock:
    with _zip_guard:
        return _zip_locks.setdefault(teryt_powiat, threading.Lock())


def _full_zip_locked(teryt_powiat: str, path: Path) -> Path:
    if not path.exists():
        data = sources.cached_get(URL.format(woj=teryt_powiat[:2], pow=teryt_powiat), binary=True,
                                  timeout=600)
        tmp = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.part")
        try:
            tmp.write_bytes(data)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    return path


def powiat_zip(teryt_powiat: str) -> Path:
    """Local copy of the complete powiat ZIP."""
    path = RAW / f"{teryt_powiat}_SHP.zip"
    with _powiat_lock(teryt_powiat), archive_cache.writer_lock(path):
        return _full_zip_locked(teryt_powiat, path)


def prepare(teryt_powiat: str) -> Path | None:
    """Use national prepared data or a county archive for the requested report."""
    configured = os.environ.get(PREPARED_ENV)
    if configured:
        path = Path(configured)
        with bdot_index.open_index(path, tuple(LAYERS)):
            return path
    if os.environ.get(PACKS_ENV):
        return None  # Spatial packs are selected once the report window is known.
    full = RAW / f"{teryt_powiat}_SHP.zip"
    selected = RAW / f"{teryt_powiat}_SHP_selected_v1.zip"
    if full.exists():
        return full
    if selected.exists():
        return selected
    with _powiat_lock(teryt_powiat), archive_cache.writer_lock(full):
        if full.exists():
            return full
        if not selected.exists():
            url = URL.format(woj=teryt_powiat[:2], pow=teryt_powiat)
            try:
                bdot_ranges.fetch_members(url, selected, tuple(LAYERS))
            except (bdot_ranges.RangeUnavailable, requests.RequestException, zipfile.BadZipFile):
                return _full_zip_locked(teryt_powiat, full)
        return selected


def _member(z: zipfile.ZipFile, code: str, ext: str) -> str | None:
    for n in z.namelist():
        if n.upper().endswith(f"OT_{code}.{ext}".upper()):
            return n
    return None


def load(teryt_powiat: str, window) -> list[dict]:
    """Features of LAYERS intersecting `window` (shapely geometry or bounds, EPSG:2180)."""
    win = window if hasattr(window, "bounds") else box(*window)
    path = prepare(teryt_powiat)
    if path is None:
        clip = win.buffer(50)
        features = bdot_packs.search(os.environ[PACKS_ENV], tuple(LAYERS), win)
        return [_feature(code, g, rec, clip) for code, g, rec in features]
    if os.environ.get(PREPARED_ENV):
        clip = win.buffer(50)
        return [_feature(code, g, rec, clip)
                for code, g, rec in bdot_index.search(path, tuple(LAYERS), win)]
    try:
        return _load_archive(path, win)
    except (zipfile.BadZipFile, EOFError):
        if path.name.endswith("_SHP.zip"):
            raise
        return _load_archive(powiat_zip(teryt_powiat), win)


def _load_archive(path: Path, win) -> list[dict]:
    feats = []
    clip = win.buffer(50)
    with zipfile.ZipFile(path) as z:
        for code in LAYERS:
            names = {e: _member(z, code, e) for e in ("shp", "shx", "dbf")}
            if not all(names.values()):
                continue
            with z.open(names["shp"]) as shp, z.open(names["shx"]) as shx, z.open(names["dbf"]) as dbf:
                r = shapefile.Reader(shp=shp, shx=shx, dbf=dbf, encoding="utf-8")
                fields = [f[0] for f in r.fields[1:]]
                for sr in r.iterShapeRecords(bbox=win.bounds):
                    g = shape(sr.shape.__geo_interface__)
                    if g.is_empty or not g.intersects(win):
                        continue
                    rec = dict(zip(fields, sr.record))
                    feats.append(_feature(code, g, rec, clip))
    return feats


def _feature(code, geometry, rec, clip):
    kind, buffer_m, label = LAYERS[code]
    if kind == "road":  # Half the paved width and a 4 m verge.
        try:
            buffer_m = max(buffer_m, float(rec.get("SZER_NAWIE") or 0) / 2 + 4)
        except (TypeError, ValueError):
            pass
    return {
        "layer": code, "kind": kind, "label": label, "buffer": buffer_m,
        "geom": geometry.intersection(clip),
        "name": rec.get("NAZWA") or rec.get("NAZWA_DROG") or None,
        "version": _version_date(rec.get("POCZ_WERSJ")),
        "attrs": {ATTR[k]: rec[k] for k in ATTR if k in rec and rec[k] not in ("", None, 0, 0.0)},
    }


def _version_date(v) -> str | None:
    """POCZ_WERSJ (start of the object version) as YYYY-MM-DD; pyshp gives str or date."""
    if not v:
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat()[:10]
    s = "".join(ch for ch in str(v) if ch.isdigit())
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) >= 8 else None


ATTR = {"KAT_ZARZAD": "zarządca", "KLASA_DROG": "klasa drogi", "MATE_NAWIE": "nawierzchnia",
        "SZER_NAWIE": "szerokość [m]", "NUMER_DROG": "nr drogi", "SZEROKOSC": "szerokość [m]",
        "FOBUD": "funkcja budynku", "ZRO_DANYCH": "źródło danych", "RODZAJ": "rodzaj"}


def exclusion(feats: list[dict]):
    """Union of everything a pond must stay clear of."""
    parts = [f["geom"].buffer(f["buffer"]) if f["buffer"] else f["geom"]
             for f in feats if f["kind"] not in WATERCOURSE and f["geom"].area + f["geom"].length > 0]
    parts = [p for p in parts if p.area > 0]
    return unary_union(parts) if parts else None


def watercourses(feats: list[dict]):
    return [f for f in feats if f["kind"] in WATERCOURSE]


def rasterize(geoms, x0: float, ytop: float, cell: float, shape_: tuple[int, int],
              all_touched=False) -> np.ndarray:
    from rasterio.features import rasterize as _r
    from rasterio.transform import from_origin
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return np.zeros(shape_, bool)
    return _r(((g, 1) for g in geoms), out_shape=shape_, transform=from_origin(x0, ytop, cell, cell),
              fill=0, all_touched=all_touched, dtype="uint8").astype(bool)


def burn(z: np.ndarray, lines_mask: np.ndarray, depth: float = 1.0) -> np.ndarray:
    """Lower the terrain along mapped watercourses (classic 'stream burning')."""
    out = z.copy()
    out[lines_mask & ~np.isnan(out)] -= depth
    return out
