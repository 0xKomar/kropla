"""Surface-water flow on a parcel from the 1 m LiDAR terrain model (GUGiK NMT).

Pipeline (numpy only, no GIS binaries):
  sheet lookup (WFS index) -> download ASCII grid -> window around the parcel
  -> priority-flood depression filling (Barnes et al. 2014)
  -> D8 flow directions -> flow accumulation -> slope, TWI, closed depressions.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import cache
import hashlib
import heapq
import json
import math
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
from zipfile import ZipFile
from xml.etree import ElementTree as ET

import numpy as np
from shapely.geometry import MultiPolygon, Polygon, box, shape

from . import _native_flow, archive_cache, sources

NMT_INDEX = ("https://mapy.geoportal.gov.pl/wss/service/PZGIK/NumerycznyModelTerenuEVRF2007/"
             "WFS/Skorowidze")
RAW = archive_cache.directory("nmt", sources.ROOT / "data" / "raw" / "nmt")
RAW.mkdir(parents=True, exist_ok=True)

# D8 neighbour offsets (row, col) and distances
D8 = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
D8D = np.array([1, 2 ** .5, 1, 2 ** .5, 1, 2 ** .5, 1, 2 ** .5])


INDEX_YEARS = range(2026, 2017, -1)
NATIVE_HEIGHT_DATUM = "PL-EVRF2007-NH"


class NmtCoverageUnavailable(RuntimeError):
    """Compatible native rasters leave the requested terrain window uncovered."""


def _compatible_sheet(sheet):
    try:
        resolution = float(sheet["char_przestrz"].split()[0])
    except (AttributeError, IndexError, KeyError, ValueError):
        return False
    return (
        sheet.get("uklad_xy") == "PL-1992"
        and sheet.get("uklad_h") == NATIVE_HEIGHT_DATUM
        and resolution in (0.5, 1.0)
    )


def _archive_format(url):
    path = urlsplit(url or "").path.lower()
    return "xyz" if path.endswith(".xyz.zip") else "asc" if path.endswith(".asc") else None


_NS = {"wfs": "http://www.opengis.net/wfs/2.0", "gml": "http://www.opengis.net/gml/3.2",
       "gugik": "http://www.gugik.gov.pl"}


def _index_sheets(bounds, year, *, regional=False):
    from .nmt_archive import transport_options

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
                                 timeout=(5, 15), backoff=1.0, **transport_options("index"))
        root = ET.fromstring(xml)
        if root.tag != f"{{{_NS['wfs']}}}FeatureCollection":
            raise ValueError(f"Unexpected NMT index response for {year}")
        features = root.findall(f"wfs:member/gugik:SkorowidzNMT{year}", _NS)
        for node in features:
            fields = {el.tag.rsplit("}", 1)[-1]: el.text for el in node
                      if el.tag.startswith(f"{{{_NS['gugik']}}}") and not len(el)}
            if _archive_format(fields.get("url_do_pobrania")) is None:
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
    return (
        res, "laser" not in (sheet.get("zrodlo_danych") or "").lower(), -sheet["year"],
        _archive_format(sheet.get("url_do_pobrania")) != "asc",
    )


def _rank_sheets(sheets):
    best = {}
    for sheet in sorted(sheets, key=_sheet_rank):
        best.setdefault(sheet["godlo"], sheet)
    return list(best.values())


MAX_ARCHIVE_ALTERNATES = 2
MAX_COVERAGE_ALTERNATES = 2
MAX_XYZ_UNCOMPRESSED = 240 * 1024 ** 2
MAX_XYZ_CELLS = 16_000_000


class CorruptNmtArchive(ValueError):
    """A native ASCII grid with structurally inconsistent numeric data."""

    def __init__(self, message, header=None):
        super().__init__(message)
        self.header = header


def _archive_choices(primary, sheets):
    """Keep only strictly older candidates for the same indexed native grid."""
    keys = ("godlo", "uklad_xy", "uklad_h")
    if not _compatible_sheet(primary) or "geometry" not in primary:
        return primary
    geometry = shape(primary["geometry"])
    resolution = _sheet_rank(primary)[0]
    alternatives = [
        sheet for sheet in sheets
        if sheet["year"] < primary["year"]
        and sheet["url_do_pobrania"] != primary["url_do_pobrania"]
        and all(sheet.get(key) == primary.get(key) for key in keys)
        and sheet.get("zrodlo_danych")
        and _sheet_rank(sheet)[0] == resolution
        and "geometry" in sheet and shape(sheet["geometry"]).equals(geometry)
    ]
    unique = {}
    for sheet in sorted(alternatives, key=lambda sheet: -sheet["year"]):
        unique.setdefault(sheet["url_do_pobrania"], sheet)
    return {**primary, "archive_alternates": list(unique.values())[:MAX_ARCHIVE_ALTERNATES]}


def _same_lattice(primary_header, alternative_header, spacing):
    if primary_header is None:
        return False

    def center(hdr, axis):
        if f"{axis}llcenter" in hdr:
            return hdr[f"{axis}llcenter"]
        return hdr[f"{axis}llcorner"] + spacing / 2

    try:
        return all(
            math.isclose(
                math.remainder(center(primary_header, axis) - center(alternative_header, axis), spacing),
                0, rel_tol=0, abs_tol=1e-5,
            )
            for axis in ("x", "y")
        ) and all(math.isclose(header["cellsize"], spacing) for header in (
            primary_header, alternative_header,
        ))
    except (KeyError, ValueError):
        return False


def _read_archive_choice(primary, *, raw=None, local_only=False):
    """Return the raster and the actual source used. Network errors do not select a prior vintage."""
    try:
        header, grid = _read_sheet(primary, raw=raw, local_only=local_only)
        return {k: v for k, v in primary.items()
                if k not in {"archive_alternates", "coverage_alternates"}}, header, grid
    except CorruptNmtArchive as error:
        if error.header is None:
            raise
        for alternative in primary.get("archive_alternates", []):
            try:
                header, grid = _read_sheet(
                    alternative, raw=RAW if raw is None else raw, local_only=local_only,
                )
            except CorruptNmtArchive:
                continue
            if _same_lattice(error.header, header, _sheet_rank(primary)[0]):
                used = {
                    **alternative,
                    "archive_fallback": {
                        "reason": "corrupt_native_archive",
                        "rejected_year": primary["year"],
                        "rejected_url": primary["url_do_pobrania"],
                        "detail": str(error),
                    },
                }
                return used, header, grid
        raise



def _coverage_choices(primary, candidates):
    """Use other verified vintages if the preferred sheet has real NoData."""
    same_grid = [
        candidate for candidate in candidates
        if candidate["godlo"] == primary["godlo"]
        and candidate["url_do_pobrania"] != primary["url_do_pobrania"]
        and _compatible_sheet(candidate)
        and _sheet_rank(candidate)[0] == _sheet_rank(primary)[0]
    ]
    # Prefer the cheapest compatible archive format when ranks otherwise agree.
    alternates = {}
    for candidate in sorted(same_grid, key=_sheet_rank):
        alternates.setdefault(candidate["url_do_pobrania"], candidate)
    return {**primary, "coverage_alternates": list(alternates.values())[:MAX_COVERAGE_ALTERNATES]}

def find_sheets(bounds, years=INDEX_YEARS) -> list[dict]:
    """Best (finest, LiDAR-preferred, newest) NMT sheets intersecting bounds (EPSG:2180)."""
    with ThreadPoolExecutor(max_workers=4) as workers:
        year_groups = list(workers.map(lambda year: _index_sheets(bounds, year, regional=True), years))
    sheets = [sheet for group in year_groups for sheet in group if _compatible_sheet(sheet)]
    return [
        _coverage_choices(_archive_choices(primary, sheets), sheets)
        for primary in _rank_sheets(sheets)
    ]


def _region_sheets(directory, bounds):
    manifest = json.loads((directory / "index.json").read_text())
    return _select_region_sheets(manifest, bounds)


def _select_region_sheets(manifest, bounds):
    if manifest["version"] != 1 or not box(*manifest["bounds"]).covers(box(*bounds)):
        return []
    requested = box(*bounds)
    return sorted(
        (sheet for sheet in manifest["sheets"]
         if _compatible_sheet(sheet) and shape(sheet["geometry"]).intersects(requested)),
        key=_sheet_rank,
    )


def load_dem(bounds, buffer=300.0):
    """DEM window with the archive grid and provenance, optionally served by a prepared region."""
    x0, y0, x1, y1 = bounds[0] - buffer, bounds[1] - buffer, bounds[2] + buffer, bounds[3] + buffer
    area = (x0, y0, x1, y1)
    @cache
    def indexed_sources():
        return find_sheets(area)

    catalog_path = os.environ.get("KOWR_NMT_COG_CATALOG")
    manifest_path = os.environ.get("KOWR_NMT_COG_MANIFEST")
    cog_base = os.environ.get("KOWR_NMT_COG_BASE_URL")
    require_transfer = os.environ.get("KOWR_NMT_REQUIRE_TRANSFER") == "1"
    if require_transfer and (
        not cog_base or os.environ.get("KOWR_NMT_TRANSFER") not in {"cog", "gzip"}
    ):
        raise ValueError("A required NMT transfer needs a prepared origin and an explicit arm")
    if cog_base:
        from . import nmt_cog

        try:
            if catalog_path or not manifest_path:
                from . import nmt_cog_catalog

                data = nmt_cog_catalog.load_window(
                    area, Path(catalog_path) if catalog_path else None, cog_base,
                    edge_sources=indexed_sources if not os.environ.get("KOWR_NMT_REGION") else None,
                )
            else:
                data = nmt_cog.load_window(area, Path(manifest_path), cog_base)
            if data is not None:
                return data
        except (KeyError, TypeError, ValueError, OSError, nmt_cog.CogSourceError):
            if require_transfer:
                raise
        if require_transfer:
            raise nmt_cog.CogSourceError("Required prepared NMT source left a coverage gap")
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
    sheets = indexed_sources()
    if not sheets:
        raise NmtCoverageUnavailable("No compatible PL-1992/EVRF2007 NMT archive covers the area")
    from .nmt_coverage import archive_window_impossible

    if archive_window_impossible(area, sheets):
        raise NmtCoverageUnavailable("Compatible NMT archive extents cannot cover the analysis window")
    result = _assemble_dem(area, sheets)
    if not result[0].size or not np.isfinite(result[0]).all():
        raise NmtCoverageUnavailable("Compatible NMT archives leave gaps in the analysis window")
    return result


def _assemble_dem(area, sheets, *, raw=None, local_only=False):
    z, west, north, cell, used = _assemble_native(area, sheets, raw=raw, local_only=local_only)
    return z, west, north, cell, _dem_meta(used)


def _assemble_native(area, sheets, *, raw=None, local_only=False):
    x0, y0, x1, y1 = area
    if not sheets or not all(_compatible_sheet(sheet) for sheet in sheets):
        raise NmtCoverageUnavailable("Native analysis requires compatible source grids at 1 m or finer")
    cell = 1.0
    nx, ny = int(round(x1 - x0)), int(round(y1 - y0))
    z = np.full((ny, nx), np.nan)
    used = []
    loaded = []
    used_alternate = False
    with ThreadPoolExecutor(max_workers=4) as workers:
        grids = workers.map(lambda sheet: _read_archive_choice(
            sheet, raw=raw, local_only=local_only,
        ), sheets)
        for primary, (sheet, hdr, arr) in zip(sheets, grids, strict=True):
            if not math.isclose(hdr["cellsize"], _sheet_rank(sheet)[0], rel_tol=0, abs_tol=1e-6):
                raise NmtCoverageUnavailable("Native NMT metadata and archive spacing disagree")
            loaded.append((primary, hdr))
            used_alternate |= "archive_fallback" in sheet
            if _paste_sheet(z, hdr, arr, x0, y1, cell):
                used.append(sheet)
    if not np.isfinite(z).all():
        # Try each sheet's best remaining source before opening lower-ranked
        # archives. Their footprints can overlap the same NoData boundary.
        for level in range(MAX_COVERAGE_ALTERNATES):
            for primary, header in loaded:
                alternatives = primary.get("coverage_alternates", [])
                if level >= len(alternatives):
                    continue
                alternate = alternatives[level]
                if not _has_footprint_gaps(z, alternate, x0, y1, cell):
                    continue
                try:
                    hdr, arr = _read_sheet(
                        alternate, raw=RAW if raw is None else raw, local_only=local_only,
                    )
                except (OSError, ValueError, RuntimeError):
                    continue
                if not _same_lattice(header, hdr, _sheet_rank(primary)[0]):
                    continue
                if _paste_sheet(z, hdr, arr, x0, y1, cell):
                    used.append({**alternate, "archive_fallback": {
                        "reason": "native_archive_nodata", "rejected_year": primary["year"],
                        "rejected_url": primary["url_do_pobrania"],
                        "detail": "Compatible archive contributed cells missing from the preferred grid",
                    }})
                if np.isfinite(z).all():
                    break
            if np.isfinite(z).all():
                break
    if used_alternate and not np.isfinite(z).all():
        raise CorruptNmtArchive("The earlier native grid cannot cover the complete analysis window")
    return z, x0, y1, cell, used


def _has_footprint_gaps(window, sheet, x0, north, cell):
    if "geometry" not in sheet:
        return True
    west, south, east, top = shape(sheet["geometry"]).bounds
    left = max(0, math.floor((west - x0) / cell))
    right = max(0, math.ceil((east - x0) / cell))
    start = max(0, math.floor((north - top) / cell))
    stop = max(0, math.ceil((north - south) / cell))
    return bool(np.isnan(window[start:stop, left:right]).any())


def _dem_meta(used):
    return {
        "sheets": [(s["godlo"], s["year"], s["zrodlo_danych"], s["char_przestrz"]) for s in used],
        "sheets_info": [{
            "sheet": s["godlo"], "year": s["year"], "source": s.get("zrodlo_danych"),
            "resolution": s.get("char_przestrz"), "url": s.get("url_do_pobrania"),
            "registration": s.get("nr_zglosz"), "vertical_error_m": s.get("blad_sr_wys"),
            **({"archive_fallback": s["archive_fallback"]} if "archive_fallback" in s else {}),
        } for s in used],
    }


def _sheet_origin(hdr):
    spacing = hdr["cellsize"]
    west = hdr.get("xllcenter", hdr.get("xllcorner", 0) + spacing / 2) - spacing / 2
    north = (hdr.get("yllcenter", hdr.get("yllcorner", 0) + spacing / 2)
             - spacing / 2 + hdr["nrows"] * spacing)
    return west, north


def _paste_sheet(window, hdr, grid, x0, north, cell):
    """Crop before expanding coarse cells; reproduce archive-grid placement and precedence."""
    c = hdr["cellsize"]
    sx0, sy_top = _sheet_origin(hdr)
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
        return False
    if repeat == 1:
        source = grid[rs, cs]
    else:
        source = grid[np.ix_(np.arange(rs.start, rs.stop) // repeat,
                            np.arange(cs.start, cs.stop) // repeat)]
    target = window[rs.start-row:rs.stop-row, cs.start-col:cs.stop-col]
    filled = np.isnan(target) & np.isfinite(source)
    np.copyto(target, source, where=filled)
    return bool(filled.any())


def _read_prepared_grid(path, expected_url):
    try:
        hdr = json.loads(path.with_suffix(".hdr.json").read_text())
        arr = np.load(path.with_suffix(".npy"), mmap_mode="r", allow_pickle=False)
        if (
            arr.shape == (int(hdr["nrows"]), int(hdr["ncols"]))
            and arr.dtype == np.dtype("float32")
            and (expected_url is None or hdr.get("source_url") == expected_url)
        ):
            return hdr, arr
    except (OSError, ValueError, KeyError, TypeError, EOFError):
        pass
    return None


def _read_sheet(s: dict, *, raw=None, local_only=False):
    """Use a memory-mapped raster, deriving it from the original archive if necessary."""
    stem = f"{s['godlo']}_{s['year']}"
    shared = bool(os.environ.get(archive_cache.ENV))
    if raw is not None or shared:
        identity = hashlib.sha256(s["url_do_pobrania"].encode()).hexdigest()[:16]
        stem = f"{stem}_{identity}"
    raw = RAW if raw is None else raw
    path = raw / f"{stem}.asc"
    expected_url = s["url_do_pobrania"] if local_only or shared else None
    prepared = _read_prepared_grid(path, expected_url)
    if prepared is not None:
        return prepared
    if local_only:
        raise ValueError(f"Missing or invalid prepared NMT sheet {path.name}")
    raw.mkdir(parents=True, exist_ok=True)
    with archive_cache.writer_lock(path):
        prepared = _read_prepared_grid(path, expected_url)
        if prepared is not None:
            return prepared
        return _prepare_sheet(s, path)


def _parse_ascii(path):
    with path.open() as fh:
        first = fh.readline().split()
        if len(first) != 2 or first[0].lower() != "ncols":
            raise ValueError(f"Not a native NMT ASCII grid: {path.name}")
        hdr = {"ncols": float(first[1])}
        for _ in range(5):
            k, v = fh.readline().split()
            hdr[k.lower()] = float(v)
        dimensions = (hdr["nrows"], hdr["ncols"])
        if not all(value.is_integer() and value > 0 for value in dimensions):
            raise CorruptNmtArchive(f"Invalid dimensions in NMT archive {path.name}", hdr)
        expected = (int(dimensions[0]), int(dimensions[1]))
        try:
            arr = np.loadtxt(fh, dtype=np.float32, ndmin=2)
        except ValueError as error:
            raise CorruptNmtArchive(f"Invalid cell values in NMT archive {path.name}", hdr) from error
    if arr.shape != expected:
        raise CorruptNmtArchive(
            f"NMT archive {path.name} declares {expected[0]} × {expected[1]} cells "
            f"but contains {arr.shape[0]} × {arr.shape[1]}", hdr,
        )
    if not np.isfinite(arr).all():
        raise CorruptNmtArchive(f"Non-finite cell values in NMT archive {path.name}", hdr)
    arr[arr == hdr["nodata_value"]] = np.nan
    return hdr, arr



def _parse_xyz(path, spacing):
    with ZipFile(path) as archive:
        members = [entry for entry in archive.infolist() if entry.filename.lower().endswith(".xyz")]
        if len(members) != 1 or not 0 < members[0].file_size <= MAX_XYZ_UNCOMPRESSED:
            raise ValueError("Expected one bounded NMT XYZ grid in the archive")
        with archive.open(members[0]) as stream:
            points = np.loadtxt(stream, dtype=np.float64, ndmin=2)
    if not len(points) or points.shape[1] != 3 or not np.isfinite(points).all():
        raise ValueError("Invalid points in native NMT XYZ grid")
    x, y, z = points.T
    west, south, north = x.min(), y.min(), y.max()
    cols, rows = (x - west) / spacing, (north - y) / spacing
    ci, ri = np.rint(cols).astype(np.int64), np.rint(rows).astype(np.int64)
    if not (np.allclose(cols, ci, atol=1e-5, rtol=0) and np.allclose(rows, ri, atol=1e-5, rtol=0)):
        raise ValueError("NMT XYZ coordinates are not on the declared native lattice")
    width, height = int(ci.max()) + 1, int(ri.max()) + 1
    if width * height > MAX_XYZ_CELLS:
        raise ValueError("NMT XYZ grid exceeds the native sheet size limit")
    indexes = ri * width + ci
    if np.any(np.bincount(indexes) > 1):
        raise ValueError("Duplicate cell in NMT XYZ grid")
    grid = np.full((height, width), np.nan, dtype=np.float32)
    grid.flat[indexes] = np.where(z == -9999, np.nan, z)
    return {
        "ncols": width, "nrows": height, "xllcenter": float(west),
        "yllcenter": float(south), "cellsize": spacing, "nodata_value": -9999,
    }, grid


def _prepare_sheet(s, path):
    npy, hdr_path = path.with_suffix(".npy"), path.with_suffix(".hdr.json")
    if not path.exists():
        from . import nmt_archive

        nmt_archive.fetch_archive(s["url_do_pobrania"], path, _replace_file)
    if _archive_format(s["url_do_pobrania"]) == "xyz":
        hdr, arr = _parse_xyz(path, _sheet_rank(s)[0])
    else:
        hdr, arr = _parse_ascii(path)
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


def surface_flow(z: np.ndarray, cell: float):
    """Fill the terrain and compute D8 receivers and contributing cell counts."""
    kernel = _native_flow.load_kernel()
    if (kernel is not None and z.dtype in (np.float32, np.float64)
            and 0 < z.size <= np.iinfo(np.int32).max and cell > 0):
        return _native_flow.compute(kernel, z, cell, 1e-4)
    filled = priority_flood(z)
    receivers, accumulation = d8_flow(filled, cell)
    return filled, receivers, accumulation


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
