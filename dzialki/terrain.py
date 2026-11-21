"""Surface-water flow on a parcel from the 1 m LiDAR terrain model (GUGiK NMT).

Pipeline (numpy only, no GIS binaries):
  sheet lookup (WFS index) -> download ASCII grid -> window around the parcel
  -> priority-flood depression filling (Barnes et al. 2014)
  -> D8 flow directions -> flow accumulation -> slope, TWI, closed depressions.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import heapq
import json
import os
from pathlib import Path
import tempfile
from xml.etree import ElementTree as ET

import numpy as np
from shapely.geometry import MultiPolygon, Polygon, box, shape

from . import sources

NMT_INDEX = ("https://mapy.geoportal.gov.pl/wss/service/PZGIK/NumerycznyModelTerenuEVRF2007/"
             "WFS/Skorowidze")
RAW = sources.ROOT / "data" / "raw" / "nmt"
RAW.mkdir(parents=True, exist_ok=True)

# D8 neighbour offsets (row, col) and distances
D8 = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
D8D = np.array([1, 2 ** .5, 1, 2 ** .5, 1, 2 ** .5, 1, 2 ** .5])


INDEX_YEARS = range(2026, 2017, -1)
_NS = {"wfs": "http://www.opengis.net/wfs/2.0", "gml": "http://www.opengis.net/gml/3.2",
       "gugik": "http://www.gugik.gov.pl"}


def _index_sheets(bounds, year, *, regional=False):
    x0, y0, x1, y1 = bounds
    params = {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
              "TYPENAMES": f"gugik:SkorowidzNMT{year}", "COUNT": 50,
              "BBOX": f"{y0},{x0},{y1},{x1},urn:ogc:def:crs:EPSG::2180"}
    start = 0
    sheets = []
    seen = set()
    while True:
        if start:
            params["STARTINDEX"] = start
        xml = sources.cached_get(NMT_INDEX, params, min_interval=0.3, retries=2,
                                 timeout=(5, 15), backoff=1.0)
        root = ET.fromstring(xml)
        if root.tag != f"{{{_NS['wfs']}}}FeatureCollection":
            raise ValueError(f"Unexpected NMT index response for {year}")
        features = root.findall(f"wfs:member/gugik:SkorowidzNMT{year}", _NS)
        for node in features:
            fields = {el.tag.rsplit("}", 1)[-1]: el.text for el in node
                      if el.tag.startswith(f"{{{_NS['gugik']}}}") and not len(el)}
            if not (fields.get("url_do_pobrania") or "").endswith(".asc"):
                continue
            fields["year"] = year
            if regional:
                fields["geometry"] = _index_footprint(node).__geo_interface__
            sheets.append(fields)
        ids = {node.get(f"{{{_NS['gml']}}}id") for node in features}
        if None in ids or len(ids) != len(features) or seen.intersection(ids):
            raise ValueError(f"Repeated or unidentified NMT index entries for {year}")
        seen.update(ids)
        if int(root.get("numberReturned", "0")) != len(features):
            raise ValueError(f"Incomplete NMT index page for {year}")
        total = root.get("numberMatched", "")
        start += len(features)
        if total == "unknown" and len(features) < params["COUNT"]:
            return sheets
        if total == "unknown":
            continue
        if not total.isdecimal():
            raise ValueError(f"Unknown NMT index count for {year}")
        if start == int(total):
            return sheets
        if not features or start > int(total):
            raise ValueError(f"Incomplete NMT index response for {year}")


def _index_footprint(node):
    def ring(element):
        coordinates = list(map(float, element.text.split()))
        return list(zip(coordinates[1::2], coordinates[::2]))  # EPSG:2180 GML axes are N, E

    polygons = []
    for polygon in node.findall(".//gml:Polygon", _NS):
        exterior = polygon.find("gml:exterior//gml:posList", _NS)
        if exterior is None:
            raise ValueError("No outer ring in NMT index footprint")
        interiors = polygon.findall("gml:interior//gml:posList", _NS)
        polygons.append(Polygon(ring(exterior), [ring(interior) for interior in interiors]))
    geometry = polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("Missing or invalid NMT index footprint")
    return geometry


def _sheet_rank(sheet):
    res = float(sheet["char_przestrz"].split()[0])
    return (res, "laser" not in sheet["zrodlo_danych"].lower(), -sheet["year"])


def _rank_sheets(sheets):
    best = {}
    for sheet in sorted(sheets, key=_sheet_rank):
        best.setdefault(sheet["godlo"], sheet)
    return list(best.values())


def find_sheets(bounds, years=INDEX_YEARS) -> list[dict]:
    """Best (finest, LiDAR-preferred, newest) NMT sheets intersecting bounds (EPSG:2180)."""
    with ThreadPoolExecutor(max_workers=4) as workers:
        year_groups = list(workers.map(lambda year: _index_sheets(bounds, year), years))
    return _rank_sheets(sheet for group in year_groups for sheet in group)


def _region_sheets(directory, bounds):
    manifest = json.loads((directory / "index.json").read_text())
    if manifest["version"] != 1 or not box(*manifest["bounds"]).covers(box(*bounds)):
        return []
    requested = box(*bounds)
    return _rank_sheets(s for s in manifest["sheets"] if shape(s["geometry"]).intersects(requested))


def load_dem(bounds, buffer=300.0):
    """DEM window with the archive grid and provenance, optionally served by a prepared region."""
    x0, y0, x1, y1 = bounds[0] - buffer, bounds[1] - buffer, bounds[2] + buffer, bounds[3] + buffer
    area = (x0, y0, x1, y1)
    region_path = os.environ.get("KOWR_NMT_REGION")
    if region_path:
        directory = Path(region_path)
        try:
            regional = _region_sheets(directory, area)
            if regional:
                data = _assemble_dem(area, regional, raw=directory, local_only=True)
                if np.isfinite(data[0]).all():
                    return data
        except (KeyError, TypeError, ValueError, OSError):
            pass
    sheets = find_sheets(area)
    if not sheets:
        raise RuntimeError("no NMT sheet found")
    return _assemble_dem(area, sheets)


def _assemble_dem(area, sheets, *, raw=None, local_only=False):
    x0, y0, x1, y1 = area
    cell = max(1.0, min(float(s["char_przestrz"].split()[0]) for s in sheets))
    nx, ny = int(round((x1 - x0) / cell)), int(round((y1 - y0) / cell))
    z = np.full((ny, nx), np.nan)
    with ThreadPoolExecutor(max_workers=4) as workers:
        grids = workers.map(lambda s: _read_sheet(s, raw=raw, local_only=local_only), sheets)
        for hdr, arr in grids:
            _paste_sheet(z, hdr, arr, x0, y1, cell)
    meta = {"sheets": [(s["godlo"], s["year"], s["zrodlo_danych"], s["char_przestrz"]) for s in sheets],
            "sheets_info": [{"sheet": s["godlo"], "year": s["year"], "source": s.get("zrodlo_danych"),
                             "resolution": s.get("char_przestrz"), "url": s.get("url_do_pobrania"),
                             "registration": s.get("nr_zglosz"),
                             "vertical_error_m": s.get("blad_sr_wys")} for s in sheets]}
    return z, x0, y1, cell, meta


def _paste_sheet(window, hdr, grid, x0, north, cell):
    """Crop before expanding coarse cells; reproduce archive-grid placement and precedence."""
    c = hdr["cellsize"]
    sx0 = hdr.get("xllcenter", hdr.get("xllcorner", 0) + c / 2) - c / 2
    sy_top = hdr.get("yllcenter", hdr.get("yllcorner", 0) + c / 2) - c / 2 + hdr["nrows"] * c
    repeat = 1
    if c < cell * 0.99:
        step = round(cell / c)
        grid, c = grid[::step, ::step], cell
    elif c > cell * 1.01:
        repeat, c = round(c / cell), cell
    col, row = round((x0 - sx0) / c), round((sy_top - north) / c)
    rs = slice(max(row, 0), min(row + window.shape[0], grid.shape[0] * repeat))
    cs = slice(max(col, 0), min(col + window.shape[1], grid.shape[1] * repeat))
    if rs.stop <= rs.start or cs.stop <= cs.start:
        return
    if repeat == 1:
        source = grid[rs, cs]
    else:
        source = grid[np.ix_(np.arange(rs.start, rs.stop) // repeat,
                            np.arange(cs.start, cs.stop) // repeat)]
    target = window[rs.start-row:rs.stop-row, cs.start-col:cs.stop-col]
    np.copyto(target, source, where=np.isnan(target))


def _read_sheet(s: dict, *, raw=None, local_only=False):
    """Use a memory-mapped native raster, deriving it from its archive ASCII grid on a cold read."""
    stem = f"{s['godlo']}_{s['year']}"
    if raw is None:
        raw = RAW
    else:
        identity = hashlib.sha256(s["url_do_pobrania"].encode()).hexdigest()[:16]
        stem = f"{stem}_{identity}"
    path = raw / f"{stem}.asc"
    npy, hdr_path = path.with_suffix(".npy"), path.with_suffix(".hdr.json")
    try:
        hdr = json.loads(hdr_path.read_text())
        arr = np.load(npy, mmap_mode="r", allow_pickle=False)
        if (arr.shape == (int(hdr["nrows"]), int(hdr["ncols"])) and arr.dtype == np.dtype("float32")
                and (not local_only or hdr.get("source_url") == s["url_do_pobrania"])):
            return hdr, arr
    except (OSError, ValueError, KeyError, TypeError, EOFError):
        pass
    if local_only:
        raise ValueError(f"Missing or invalid prepared NMT sheet {path.name}")
    raw.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        content = sources.cached_get(s["url_do_pobrania"], binary=True, timeout=300)
        _replace_file(path, lambda fh: fh.write(content))
    with path.open() as fh:
        hdr = {}
        for _ in range(6):
            k, v = fh.readline().split()
            hdr[k.lower()] = float(v)
        arr = np.loadtxt(fh, dtype=np.float32, ndmin=2)
    if arr.shape != (int(hdr["nrows"]), int(hdr["ncols"])):
        raise ValueError(f"Incomplete NMT archive sheet {path.name}")
    arr[arr == hdr["nodata_value"]] = np.nan
    hdr["source_url"] = s["url_do_pobrania"]
    _replace_file(npy, lambda fh: np.save(fh, arr))
    _replace_file(hdr_path, lambda fh: fh.write(json.dumps(hdr).encode()))
    return hdr, arr


def _replace_file(path, write):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fh:
        temporary = Path(fh.name)
        try:
            write(fh)
            fh.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def priority_flood(z: np.ndarray, eps=1e-4) -> np.ndarray:
    """Fill depressions so every cell drains to the edge (epsilon variant)."""
    ny, nx = z.shape
    filled = np.where(np.isnan(z), -1e9, z).astype(np.float64)
    done = np.zeros(z.shape, bool)
    heap = []
    for r in range(ny):
        for c in (0, nx - 1):
            heap.append((filled[r, c], r, c)); done[r, c] = True
    for c in range(1, nx - 1):
        for r in (0, ny - 1):
            heap.append((filled[r, c], r, c)); done[r, c] = True
    heapq.heapify(heap)
    while heap:
        h, r, c = heapq.heappop(heap)
        for dr, dc in D8:
            rr, cc = r + dr, c + dc
            if 0 <= rr < ny and 0 <= cc < nx and not done[rr, cc]:
                done[rr, cc] = True
                if filled[rr, cc] <= h:
                    filled[rr, cc] = h + eps
                heapq.heappush(heap, (filled[rr, cc], rr, cc))
    return filled


def d8_flow(filled: np.ndarray, cell: float):
    """Steepest-descent receiver index per cell (-1 = outlet) and flow accumulation [cells]."""
    ny, nx = filled.shape
    pad = np.pad(filled, 1, constant_values=-1e12)
    best = np.zeros_like(filled)
    rec = np.full(filled.shape, -1, dtype=np.int64)
    idx = np.arange(ny * nx).reshape(ny, nx)
    for k, (dr, dc) in enumerate(D8):
        nb = pad[1 + dr:1 + dr + ny, 1 + dc:1 + dc + nx]
        s = (filled - nb) / (D8D[k] * cell)
        better = s > best
        best = np.where(better, s, best)
        tgt_r = np.clip(np.arange(ny)[:, None] + dr, 0, ny - 1)
        tgt_c = np.clip(np.arange(nx)[None, :] + dc, 0, nx - 1)
        inside = (np.arange(ny)[:, None] + dr >= 0) & (np.arange(ny)[:, None] + dr < ny) & \
                 (np.arange(nx)[None, :] + dc >= 0) & (np.arange(nx)[None, :] + dc < nx)
        rec = np.where(better & inside, idx[tgt_r, tgt_c], np.where(better, -1, rec))
    order = np.argsort(-filled, axis=None, kind="stable")
    acc = np.ones(ny * nx)
    recf = rec.ravel()
    for i in order:                       # high to low: pass accumulated area downstream
        j = recf[i]
        if j >= 0:
            acc[j] += acc[i]
    return rec, acc.reshape(ny, nx)


def slope_deg(z: np.ndarray, cell: float) -> np.ndarray:
    gy, gx = np.gradient(np.where(np.isnan(z), np.nanmean(z), z), cell)
    return np.degrees(np.arctan(np.hypot(gx, gy)))


def hillshade(z, cell, az=315, alt=45):
    gy, gx = np.gradient(np.where(np.isnan(z), np.nanmean(z), z), cell)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    a, b = np.radians(360 - az + 90), np.radians(alt)
    return np.clip(np.sin(b) * np.cos(slope) + np.cos(b) * np.sin(slope) * np.cos(a - aspect), 0, 1)


def scs_runoff_mm(p_mm: float, cn: float) -> float:
    """SCS curve-number runoff for a storm of p_mm."""
    s = 25400 / cn - 254
    ia = 0.2 * s
    return 0.0 if p_mm <= ia else (p_mm - ia) ** 2 / (p_mm + 0.8 * s)
