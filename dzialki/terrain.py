"""Surface-water flow on a parcel from the 1 m LiDAR terrain model (GUGiK NMT).

Pipeline (numpy only, no GIS binaries):
  sheet lookup (WFS index) -> download ASCII grid -> window around the parcel
  -> priority-flood depression filling (Barnes et al. 2014)
  -> D8 flow directions -> flow accumulation -> slope, TWI, closed depressions.
"""
from __future__ import annotations

import heapq
import json
import os
import re

import numpy as np

from . import sources

NMT_INDEX = ("https://mapy.geoportal.gov.pl/wss/service/PZGIK/NumerycznyModelTerenuEVRF2007/"
             "WFS/Skorowidze")
RAW = sources.ROOT / "data" / "raw" / "nmt"
RAW.mkdir(parents=True, exist_ok=True)

# D8 neighbour offsets (row, col) and distances
D8 = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
D8D = np.array([1, 2 ** .5, 1, 2 ** .5, 1, 2 ** .5, 1, 2 ** .5])


def find_sheets(bounds, years=range(2026, 2017, -1)) -> list[dict]:
    """Best (finest, LiDAR-preferred, newest) NMT sheets intersecting bounds (EPSG:2180)."""
    x0, y0, x1, y1 = bounds
    found = []
    for y in years:
        xml = sources.cached_get(NMT_INDEX, {
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
            "TYPENAMES": f"gugik:SkorowidzNMT{y}", "COUNT": 50,
            "BBOX": f"{y0},{x0},{y1},{x1},urn:ogc:def:crs:EPSG::2180"}, min_interval=0.3)
        for m in re.finditer(r"<gugik:SkorowidzNMT\d+.*?</gugik:SkorowidzNMT\d+>", xml, re.S):
            f = dict(re.findall(r"<gugik:(\w+)>([^<]*)</gugik:\1>", m.group(0)))
            if f.get("url_do_pobrania", "").endswith(".asc"):
                f["year"] = y
                found.append(f)
    def rank(f):
        res = float(f.get("char_przestrz", "9").split()[0])
        return (res, "laser" not in f.get("zrodlo_danych", "").lower(), -f["year"])
    best = {}
    for f in sorted(found, key=rank):
        best.setdefault(f["godlo"], f)
    return list(best.values())


def load_dem(bounds, buffer=300.0):
    """DEM window (EPSG:2180, 1 m) around bounds + buffer. Returns (z, x0, y_top, cell, meta)."""
    x0, y0, x1, y1 = bounds[0] - buffer, bounds[1] - buffer, bounds[2] + buffer, bounds[3] + buffer
    sheets = find_sheets((x0, y0, x1, y1))
    if not sheets:
        raise RuntimeError("no NMT sheet found")
    # work on a 1 m grid: finer sheets (0.5 m) are decimated, coarser ones repeated, so mixed
    # sheets paste together and the Python-level flow routing stays ~1 s per km²
    cell = max(1.0, min(float(s["char_przestrz"].split()[0]) for s in sheets))
    nx, ny = int(round((x1 - x0) / cell)), int(round((y1 - y0) / cell))
    z = np.full((ny, nx), np.nan)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as ex:      # first use: sheets download in parallel
        grids = list(ex.map(_read_sheet, sheets))
    for s, (hdr, arr) in zip(sheets, grids):
        c = hdr["cellsize"]
        sx0 = hdr.get("xllcenter", hdr.get("xllcorner", 0) + c / 2) - c / 2
        sy_top = hdr.get("yllcenter", hdr.get("yllcorner", 0) + c / 2) - c / 2 + hdr["nrows"] * c
        if c < cell * 0.99:
            k = int(round(cell / c))
            arr, c = arr[::k, ::k], cell
        elif c > cell * 1.01:
            k = int(round(c / cell))
            arr, c = np.repeat(np.repeat(arr, k, 0), k, 1), cell
        # paste overlapping part (same 1 m grid assumed)
        ci0, ri0 = int(round((x0 - sx0) / c)), int(round((sy_top - y1) / c))
        rs, cs = slice(max(ri0, 0), min(ri0 + ny, arr.shape[0])), slice(max(ci0, 0), min(ci0 + nx, arr.shape[1]))
        sub = arr[rs, cs]
        dr, dc = rs.start - ri0, cs.start - ci0
        tgt = z[dr:dr + sub.shape[0], dc:dc + sub.shape[1]]
        np.copyto(tgt, sub, where=np.isnan(tgt))
    meta = {"sheets": [(s["godlo"], s["year"], s["zrodlo_danych"], s["char_przestrz"]) for s in sheets],
            "sheets_info": [{"sheet": s["godlo"], "year": s["year"], "source": s.get("zrodlo_danych"),
                             "resolution": s.get("char_przestrz"), "url": s.get("url_do_pobrania"),
                             "registration": s.get("nr_zglosz"),
                             "vertical_error_m": s.get("blad_sr_wys")} for s in sheets]}
    return z, x0, y1, cell, meta


def _read_sheet(s: dict):
    """ASCII grid sheet -> (header, float32 array with NaN). The parsed grid is cached next to
    the .asc as .npy (np.loadtxt of a 2000x2000 sheet takes ~1 s, np.load ~20 ms)."""
    path = RAW / f"{s['godlo']}_{s['year']}.asc"
    npy, hdr_path = path.with_suffix(".npy"), path.with_suffix(".hdr.json")
    if npy.exists() and hdr_path.exists():
        return json.loads(hdr_path.read_text()), np.load(npy)
    if not path.exists():
        tmp = path.with_suffix(f".{os.getpid()}.part")
        tmp.write_bytes(sources.cached_get(s["url_do_pobrania"], binary=True, timeout=300))
        tmp.replace(path)
    with open(path) as fh:
        hdr = {}
        for _ in range(6):
            k, v = fh.readline().split()
            hdr[k.lower()] = float(v)
        arr = np.loadtxt(fh, dtype=np.float32)
    arr[arr == hdr["nodata_value"]] = np.nan
    tmp = npy.with_suffix(f".{os.getpid()}.tmp.npy")
    np.save(tmp, arr)
    tmp.replace(npy)
    hdr_path.write_text(json.dumps(hdr))
    return hdr, arr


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
