"""Where does water flow on a parcel, where could a pond, a ditch weir or a windbreak go?

    uv run --no-sync python parcel_terrain.py 260305_5.0022.271/2 [--radius 150]

Inputs: ULDK parcel, GUGiK 1 m LiDAR terrain model (NMT, open-data sheets),
BDOT10k topographic objects (roads, rails, ditches, streams, water, buildings, forest),
IMGW hourly wind (two nearest synop stations).
Outputs: data/terrain/<parcel>.png, .json and an interactive map <parcel>.html
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.path import Path as MPath
from pyproj import Transformer
from shapely import wkt
from shapely.errors import ShapelyError
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import substring, unary_union

from dzialki import bdot, imgw, nmt_overview, sources, terrain, webmap

OUT = Path("data/terrain")
CN = 78            # SCS curve number: row crops, straight rows, hydrologic group B/C (loess)
STORMS = [20, 35, 50]   # mm/day: frequent, ~yearly, ~5-10-yearly daily maxima in S Poland
TREE_H = 10.0      # windbreak height [m]
DAM_H = [1.0, 1.5, 2.0]  # pond embankment heights [m]
POND_RMAX = 60.0   # max reach of a pond basin from its dam [m]
WEIR_H = 0.6       # water held by a ditch weir (zastawka) [m]
DITCH_B, DITCH_M = 0.6, 1.5   # typical ditch bottom width [m] and bank slope 1:m
TO_WGS = Transformer.from_crs(2180, 4326, always_xy=True)


def neighbouring_parcel_at(x: float, y: float):
    """Optional attribution for a modeled point outside the selected parcel."""
    try:
        return sources.parcel_at(x, y)
    except (OSError, RuntimeError, ValueError, ShapelyError):
        return None


def raster_mask(geom, x0, ytop, cell, shape):
    ny, nx = shape
    xs = x0 + (np.arange(nx) + 0.5) * cell
    ys = ytop - (np.arange(ny) + 0.5) * cell
    X, Y = np.meshgrid(xs, ys)
    m = np.zeros(shape, bool)
    polys = getattr(geom, "geoms", [geom])
    points = np.c_[X.ravel(), Y.ravel()]
    for p in polys:
        mask = MPath(np.asarray(p.exterior.coords)).contains_points(points).reshape(shape)
        for hole in p.interiors:
            mask &= ~MPath(np.asarray(hole.coords)).contains_points(points).reshape(shape)
        m |= mask
    return m, X, Y


def pick_ponds(acc, zone, X, Y, slope_s, rec, n=3, min_sep=60.0, max_slope=6.0):
    """Candidate pond cells: largest contributing area on gentle ground (smoothed slope
    < max_slope) inside the allowed zone; one per flow path, spaced apart."""
    cand = np.where(zone & (slope_s < max_slope), acc, 0).ravel()
    recf = rec.ravel()
    used = set()
    picks = []
    for i in np.argsort(-cand)[:20000]:
        if cand[i] < 200:          # < 0.02 ha contributing area: not worth it
            break
        if i in used:
            continue
        x, y = X.ravel()[i], Y.ravel()[i]
        if all(np.hypot(x - px, y - py) > min_sep for px, py, *_ in picks):
            picks.append((x, y, i))
            j = i                                  # mark the downstream path as taken
            for _ in range(5000):
                used.add(j); j = recf[j]
                if j < 0:
                    break
        if len(picks) == n:
            break
    return picks


def upstream_mask(rec, i, shape, radius_cells):
    """Cells within radius whose D8 path passes through cell i (the dam site)."""
    ny, nx = shape
    r0, c0 = divmod(int(i), nx)
    rs, cs = slice(max(r0 - radius_cells, 0), min(r0 + radius_cells + 1, ny)), \
        slice(max(c0 - radius_cells, 0), min(c0 + radius_cells + 1, nx))
    idx = np.arange(ny * nx).reshape(ny, nx)[rs, cs].ravel()
    recf = rec.ravel()
    cur, hit = idx.copy(), idx == i
    for _ in range(4 * radius_cells):
        alive = (cur >= 0) & ~hit
        if not alive.any():
            break
        cur = np.where(alive, recf[np.clip(cur, 0, None)], cur)
        hit |= cur == i
    m = np.zeros(ny * nx, bool)
    m[idx[hit]] = True
    return m.reshape(shape)


def pond_basin(z, rec, i, cell, excl):
    """Storage behind an embankment at cell i for each dam height: flooded upstream cells
    lower than the crest, within POND_RMAX, outside the exclusion zone."""
    up = upstream_mask(rec, i, z.shape, int(POND_RMAX / cell)) & ~excl
    z0 = z.ravel()[i]
    out = []
    for h in DAM_H:
        flood = up & (z < z0 + h)
        flood.ravel()[i] = True
        out.append({"dam_h_m": h, "area_m2": int(flood.sum() * cell * cell),
                    "volume_m3": round(float(np.nansum((z0 + h - z)[flood]) * cell * cell), 1),
                    "mask": flood})
    return out


def pick_weirs(ditches, zone_geom, acc, zmin, x0, ytop, cell, n=4, min_sep=100.0):
    """Weir (zastawka) sites on mapped ditches/streams inside the search zone: points with
    the largest upslope area; backwater length and storage from the local bed slope."""
    ny, nx = acc.shape

    def at(arr, x, y):
        c, r = int((x - x0) / cell), int((ytop - y) / cell)
        return arr[r, c] if 0 <= r < ny and 0 <= c < nx else np.nan

    pts = []
    for f in ditches:
        for ln in getattr(f["geom"], "geoms", [f["geom"]]):
            if ln.geom_type != "LineString" or ln.length < 30:
                continue
            for d in np.arange(10, ln.length - 10, 10.0):
                p = ln.interpolate(d)
                if not zone_geom.contains(p):
                    continue
                za, zb = at(zmin, *ln.interpolate(max(d - 50, 0)).coords[0]), \
                    at(zmin, *ln.interpolate(min(d + 50, ln.length)).coords[0])
                span = min(d, 50) + min(ln.length - d, 50)
                s = abs(za - zb) / span if span > 0 and not np.isnan(za + zb) else np.nan
                pts.append((float(at(acc, p.x, p.y)), p.x, p.y, s, f, ln, d, za, zb))
    picks = []
    for a, x, y, s, f, ln, d, za, zb in sorted(pts, key=lambda t: -t[0] if not np.isnan(t[0]) else 0):
        if all(np.hypot(x - q["x"], y - q["y"]) > min_sep for q in picks):
            s_eff = max(s if not np.isnan(s) else 0.005, 0.001)
            L = min(WEIR_H / s_eff, 800.0)
            area = DITCH_B * WEIR_H + DITCH_M * WEIR_H ** 2
            # the backwater runs up the ditch: towards the higher bed (or the smaller upslope area)
            if not np.isnan(za + zb) and za != zb:
                up_is_start = za > zb
            else:
                aa = at(acc, *ln.interpolate(max(d - 50, 0)).coords[0])
                ab = at(acc, *ln.interpolate(min(d + 50, ln.length)).coords[0])
                up_is_start = bool(aa < ab) if not np.isnan(aa + ab) else True
            seg = substring(ln, max(d - L, 0.0), d) if up_is_start else substring(ln, d, min(d + L, ln.length))
            picks.append({"x": round(x, 1), "y": round(y, 1), "contributing_area_ha": round(a / 1e4, 2),
                          "bed_slope_pct": round(s_eff * 100, 2), "backwater_m": round(L),
                          "storage_m3": round(0.5 * area * L), "watercourse": f["label"],
                          "name": f["name"],
                          "backwater_xy": [[round(cx, 1), round(cy, 1)] for cx, cy in seg.coords]
                          if seg.geom_type == "LineString" and seg.length > 0 else []})
        if len(picks) == n:
            break
    return picks


def flow_lines(area_m2, rec, keep, thr=2000.0):
    """Vectorise the D8 flow network (cells draining >= thr m²) into LineStrings split by
    size class, for the web map."""
    ny, nx = area_m2.shape
    a, recf = area_m2.ravel(), rec.ravel()
    on = (a >= thr) & keep.ravel()
    donors = np.zeros(a.size, np.int32)
    on_idx = np.flatnonzero(on)
    tgt = recf[on_idx]
    ok = (tgt >= 0)
    ok[ok] = on[tgt[ok]]
    np.add.at(donors, tgt[ok], 1)
    visited = np.zeros(a.size, bool)
    cls = lambda v: 0 if v < 1e4 else 1 if v < 5e4 else 2 if v < 2e5 else 3
    out = []
    for h in on_idx[donors[on_idx] == 0]:
        path, i = [h], h
        visited[h] = True
        while True:
            j = recf[i]
            if j < 0 or not on[j]:
                break
            path.append(j)
            if visited[j]:
                break
            visited[j] = True
            i = j
        seg, k = [path[0]], cls(a[path[0]])
        for p in path[1:]:
            seg.append(p)
            if cls(a[p]) != k:
                out.append((seg, k, a[seg[-1]])); seg, k = [p], cls(a[p])
        if len(seg) > 1:
            out.append((seg, k, a[seg[-1]]))
    return out


def cells_to_xy(idx, x0, ytop, cell, nx):
    r, c = np.divmod(np.asarray(idx), nx)
    return np.c_[x0 + (c + 0.5) * cell, ytop - (r + 0.5) * cell]


def mask_to_poly(mask, x0, ytop, cell):
    from rasterio.features import shapes
    from rasterio.transform import from_origin
    from shapely.geometry import shape
    polys = [shape(g) for g, v in shapes(mask.astype("uint8"), mask=mask,
                                         transform=from_origin(x0, ytop, cell, cell)) if v]
    return unary_union(polys) if polys else None


def windbreak(geom, prev_deg):
    th = np.radians(prev_deg)                     # wind FROM this bearing
    u = np.array([np.sin(th), np.cos(th)])        # unit vector pointing upwind
    perp = np.array([u[1], -u[0]])
    c = np.array(geom.centroid.coords[0])
    pts = np.concatenate([np.asarray(part.exterior.coords) for part in getattr(geom, "geoms", [geom])])
    base = c + u * (((pts - c) @ u).max() + 5)
    half = max(np.ptp((pts - c) @ perp) / 2 + 20, 60)
    wb = np.array([base - perp * half, base + perp * half])
    prot = 15 * TREE_H
    shelter = np.array([wb[0], wb[1], wb[1] - u * prot, wb[0] - u * prot])
    return wb, shelter, u, c


def nearby_labels(p: Point, feats, dist=30.0):
    lab = sorted({f["label"] for f in feats if f["geom"].distance(p) <= dist})
    return lab


def inflow_points(area_m2, rec, pmask, x0, ytop, cell, n=3, min_ha=0.3, min_sep=40.0):
    """Where water from upslope enters the parcel: donor cells just outside the boundary whose
    D8 receiver is inside, grouped (min_sep apart), largest contributing area first."""
    ny, nx = area_m2.shape
    recf, pm, a = rec.ravel(), pmask.ravel(), area_m2.ravel()
    entering = np.flatnonzero((~pm) & (recf >= 0) & pm[np.clip(recf, 0, None)])
    picks = []
    for i in entering[np.argsort(-a[entering])]:
        if a[i] < min_ha * 1e4:
            break
        x, y = cells_to_xy([i], x0, ytop, cell, nx)[0]
        if all(np.hypot(x - p["x"], y - p["y"]) > min_sep for p in picks):
            picks.append({"x": round(float(x), 1), "y": round(float(y), 1),
                          "contributing_area_ha": round(float(a[i]) / 1e4, 2)})
        if len(picks) == n:
            break
    return picks


class PredominantlyNonAgricultural(ValueError):
    """Mapped non-agricultural cover occupies most of the selection."""


def check_land_cover(geom, features):
    labels = {"water": "wody powierzchniowe", "builtup": "zabudowa",
              "building": "zabudowa", "forest": "teren leśny lub zadrzewiony"}
    parts = []
    covers = set()
    for feature in features:
        label = labels.get(feature["kind"])
        if label and feature["geom"].intersects(geom):
            part = feature["geom"].intersection(geom)
            if part.area > 0:
                parts.append(part)
                covers.add(label)
    if parts and geom.area > 0:
        covered = unary_union(parts).area / geom.area
        if covered > 0.5:
            raise PredominantlyNonAgricultural(
                f"Według BDOT10k ok. {covered:.0%} wybranego obszaru to "
                f"{', '.join(sorted(covers))}. Wybierz pole uprawne, aby przygotować raport."
            )


def analyze(parcel_id: str, radius: float = 150.0, buffer: float = 300.0, no_bdot: bool = False,
            wind=None, geom=None, terrain_mode="native", county_prefixes=None, own_geometries=None) -> dict:
    """Run the whole terrain analysis without writing files.

    Returns {"stats": JSON-ready numbers (what the CLI writes to <parcel>.json), and the
    working objects for maps / further analysis: geometries in EPSG:2180, the DEM grid,
    flow arrays, BDOT10k features, pond basins, wind rose}.
    `wind`: optional callable returning (rose, mean_speed, station names, observed years), e.g. a download
    already started in another thread; by default the two nearest IMGW stations are read.
    `geom`: EPSG:2180 parcel geometry already resolved by the caller."""
    t0 = time.time()
    if geom is None:                     # geometry (EPSG:2180) may be passed in to avoid a ULDK call
        rows = sources._uldk({"request": "GetParcelById", "id": parcel_id, "result": "geom_wkt", "srid": "2180"})
        if not rows:
            raise LookupError(f"parcel {parcel_id} not found in ULDK")
        geom = wkt.loads(rows[0].split(";", 1)[1])
    lon, lat = TO_WGS.transform(geom.centroid.x, geom.centroid.y)
    overview = terrain_mode == "overview"
    load_dem = nmt_overview.load_dem if overview else terrain.load_dem
    z, x0, ytop, cell, meta = load_dem(geom.bounds, buffer)
    ny, nx = z.shape
    window = box(x0, ytop - ny * cell, x0 + nx * cell, ytop)
    t_dem = time.time()

    # --- BDOT10k: exclusion zone + watercourses burnt into the DEM -----------------
    counties = county_prefixes or [parcel_id[:4]]
    if os.environ.get(bdot.PREPARED_ENV) or os.environ.get(bdot.PACKS_ENV):
        counties = counties[:1]  # National prepared sources already cover the whole window.
    feats = [] if no_bdot else [f for county in counties for f in bdot.load(county, window)]
    check_land_cover(geom, feats)
    excl_geom = bdot.exclusion(feats)
    excl = bdot.rasterize([excl_geom], x0, ytop, cell, z.shape)
    wcs = bdot.watercourses(feats)
    wc = bdot.rasterize([f["geom"] for f in wcs], x0, ytop, cell, z.shape, all_touched=True)
    zb = bdot.burn(z, wc, 1.0)
    t1 = time.time()

    filled, rec, acc = terrain.surface_flow(zb, cell)
    t2 = time.time()
    dep = np.where(np.isnan(z), 0, filled - np.nan_to_num(zb, nan=filled.min()))
    dep[(dep < 0.02) | wc] = 0                            # ignore epsilon noise and burnt ditches
    slope = terrain.slope_deg(z, cell)
    area_m2 = acc * cell * cell

    pmask, X, Y = raster_mask(geom, x0, ytop, cell, z.shape)
    if overview and not pmask.any():
        raise ValueError("The parcel is smaller than the 5 m grid can represent")
    search = geom.buffer(radius)
    zone, _, _ = raster_mask(search, x0, ytop, cell, z.shape)

    recf, pm = rec.ravel(), pmask.ravel()
    entering = (~pm) & (recf >= 0) & pm[np.clip(recf, 0, None)]
    inflow_area_ha = float(area_m2.ravel()[entering].sum() / 1e4)
    leaving = pm & ((recf < 0) | ~pm[np.clip(recf, 0, None)])
    outflow_area_ha = float(area_m2.ravel()[leaving].sum() / 1e4)
    parcel_ha = geom.area / 1e4

    # --- ponds ------------------------------------------------------------------------
    from scipy.ndimage import minimum_filter, uniform_filter
    slope_s = uniform_filter(np.nan_to_num(slope), size=max(3, int(10 / cell)))
    allowed = zone & ~excl & ~wc
    picks = [] if overview else pick_ponds(area_m2, allowed, X, Y, slope_s, rec)
    points = [Point(x, y) for x, y, _ in picks]
    outside = [(x, y) for (x, y, _), point in zip(picks, points) if not geom.contains(point)]
    t_pond_uldk = time.monotonic()
    if outside:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=min(5, len(outside))) as workers:
            hits = dict(zip(outside, workers.map(lambda xy: neighbouring_parcel_at(*xy), outside)))
    else:
        hits = {}
    pond_uldk_s = time.monotonic() - t_pond_uldk
    ponds, basins, neighbours = [], [], {}
    for k, ((x, y, i), p) in enumerate(zip(picks, points), 1):
        ca_ha = area_m2.ravel()[i] / 1e4
        runoff = {f"{p}mm": round(terrain.scs_runoff_mm(p, CN) / 1000 * ca_ha * 1e4, 1) for p in STORMS}
        bas = pond_basin(z, rec, i, cell, excl)
        inside = bool(geom.contains(p))
        candidate_parcel = (
            next((pid for pid, own in own_geometries if own.covers(p)), None)
            if inside and own_geometries else (parcel_id if inside else None)
        )
        hit = hits.get((x, y))
        own_ids = {pid for pid, _ in own_geometries} if own_geometries else {parcel_id}
        if hit and hit[0] not in own_ids:
            candidate_parcel = hit[0]
            neighbours.setdefault(hit[0], hit[1])
        ponds.append({
            "id": f"P{k}", "x": round(x, 1), "y": round(y, 1),
            "contributing_area_ha": round(ca_ha, 2), "storm_runoff_m3": runoff,
            "local_slope_deg": round(float(slope_s.ravel()[i]), 1),
            "basin": [{kk: v for kk, v in b.items() if kk != "mask"} for b in bas],
            "fills_at_35mm_pct": {f"{b['dam_h_m']}m": (round(100 * runoff["35mm"] / b["volume_m3"])
                                                       if b["volume_m3"] > 0 else None) for b in bas},
            "in_parcel": inside, "on_parcel": candidate_parcel,
            "distance_to_parcel_m": round(geom.distance(p), 1),
            "near": nearby_labels(p, feats)})
        basins.append((f"P{k}", bas[1]["mask"]))          # 1.5 m dam for the map

    # --- weirs on ditches ---------------------------------------------------------------
    zmin = minimum_filter(np.where(np.isnan(z), np.nanmax(z), z), size=3)
    weirs = [] if overview else pick_weirs(wcs, search, area_m2, zmin, x0, ytop, cell)
    for k, w in enumerate(weirs, 1):
        w["id"] = f"Z{k}"
        w["in_parcel"] = bool(geom.contains(Point(w["x"], w["y"])))
        w["distance_to_parcel_m"] = round(geom.distance(Point(w["x"], w["y"])), 1)

    dep_in = dep[pmask]
    depression = {"cells_m2": int((dep_in > 0).sum() * cell * cell),
                  "volume_m3": round(float(dep_in.sum() * cell * cell), 1),
                  "max_depth_m": round(float(dep_in.max()) if dep_in.size else 0, 2)}

    # --- what the parcel touches ---------------------------------------------------------
    touch = {}
    for f in feats:
        d = f["geom"].distance(geom)
        if d <= radius:
            t = touch.setdefault(f["label"], {"count": 0, "nearest_m": d})
            t["count"] += 1; t["nearest_m"] = round(min(t["nearest_m"], d), 1)

    if wind is not None:
        rose, mean_u, wind_st, wind_years = wind()
    else:
        rose, mean_u, wind_st, wind_years = imgw.wind_rose(lat, lon, imgw.recent_full_years(3))
    if rose is None:
        rose = pd.DataFrame(columns=["freq", "mean", "power"])
    prev_deg = int(rose.power.idxmax()) * 22.5 if not rose.empty else None
    t3 = time.time()

    stats = {
        "parcel_id": parcel_id, "area_ha": round(parcel_ha, 3), "dem": meta["sheets"],
        "elev_min_max_m": [round(float(np.nanmin(z[pmask])), 1), round(float(np.nanmax(z[pmask])), 1)],
        "mean_slope_deg": round(float(np.nanmean(slope[pmask])), 1),
        "inflow_from_upslope_ha": round(inflow_area_ha, 2),
        "total_area_leaving_parcel_ha": round(outflow_area_ha, 2),
        "inflow_points": [] if overview else inflow_points(area_m2, rec, pmask, x0, ytop, cell),
        "closed_depressions_in_parcel": depression,
        "storm_runoff_mm_CN78": {f"{p}mm": round(terrain.scs_runoff_mm(p, CN), 1) for p in STORMS},
        "search_radius_m": radius,
        "bdot10k": {"features_in_window": len(feats), "within_radius": touch,
                    "excluded_share_of_search_zone": round(float((excl & zone).sum() / max(zone.sum(), 1)), 3)},
        "pond_candidates": ponds,
        "weir_candidates": weirs,
        "wind_growing_season": {
            "prevailing_from_deg": prev_deg,
            "mean_speed_ms": round(mean_u, 2) if mean_u is not None else None,
            "stations": (f"{', '.join(wind_st)} {', '.join(map(str, wind_years))} Apr-Jul"
                         if wind_st else "brak danych"),
        },
        "timing_s": {"dem": round(t_dem - t0, 1), "data": round(t1 - t0, 1), "flow": round(t2 - t1, 1),
                     "rest": round(t3 - t2, 1), "pond_uldk_s": round(pond_uldk_s, 3)},
    }

    # --- vector layers for maps -------------------------------------------------------------
    view = geom.buffer(radius + 100)
    keep, _, _ = raster_mask(view, x0, ytop, cell, z.shape)
    lines = []
    for seg, k, amax in ([] if overview else flow_lines(area_m2, rec, keep)):
        xy = cells_to_xy(seg, x0, ytop, cell, nx)
        ls = LineString(xy).simplify(0.8)
        lines.append((ls, k, amax))
    dep_poly = None if overview else mask_to_poly((dep > 0.05) & keep, x0, ytop, cell)
    basin_polys = [(pid, mask_to_poly(m, x0, ytop, cell)) for pid, m in basins]
    wb_geom, shelter_geom = None, None
    if prev_deg is not None:
        wb, shelter, _, _ = windbreak(geom, prev_deg)
        wb_geom, shelter_geom = LineString(wb), Polygon(shelter)
    stats["timing_s"]["local_vectors_s"] = round(time.time() - t3, 3)
    return {"stats": stats, "geom": geom, "lonlat": (lon, lat), "dem_meta": meta,
            "grid": {"z": z, "x0": x0, "ytop": ytop, "cell": cell, "rec": rec, "area_m2": area_m2,
                     "dep": dep, "slope": slope, "slope_s": slope_s, "pmask": pmask, "keep": keep,
                     "wc": wc, "excl": excl},
            "feats": feats, "exclusion": excl_geom, "watercourses": wcs, "search": search, "view": view,
            "flow": lines, "depressions": dep_poly, "basins": basin_polys, "basin_masks": basins,
            "neighbours": neighbours, "windbreak": wb_geom, "shelter": shelter_geom,
            "rose": rose, "prev_deg": prev_deg, "wind_stations": wind_st, "wind_years": wind_years}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parcel_id", nargs="?", default="260305_5.0022.271/2")
    ap.add_argument("--buffer", type=float, default=300.0, help="terrain window around the parcel [m]")
    ap.add_argument("--radius", type=float, default=150.0,
                    help="search radius for ponds and weirs around the parcel [m]")
    ap.add_argument("--no-bdot", action="store_true", help="skip BDOT10k masks (terrain only)")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    r = analyze(a.parcel_id, a.radius, a.buffer, a.no_bdot)
    stats, g = r["stats"], r["grid"]
    name = a.parcel_id.replace("/", "_")
    (OUT / f"{name}.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2))
    figure(g["z"], g["x0"], g["ytop"], g["cell"], r["geom"], g["area_m2"], g["dep"],
           stats["pond_candidates"], stats["weir_candidates"], r["feats"], r["exclusion"], r["rose"],
           r["prev_deg"], stats, OUT / f"{name}.png")
    webmap.write(OUT / f"{name}.html", stats=stats, parcel=r["geom"], view=r["view"], search=r["search"],
                 feats=r["feats"], exclusion=r["exclusion"], flow=r["flow"], depressions=r["depressions"],
                 basins=r["basins"], neighbours=r["neighbours"], windbreak=r["windbreak"],
                 shelter=r["shelter"], rose=r["rose"])
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    print(f"\nmap: {OUT / (name + '.html')}")


def figure(z, x0, ytop, cell, geom, area_m2, dep, ponds, weirs, feats, excl_geom, rose, prev_deg, st, png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, LogNorm
    from scipy.ndimage import maximum_filter

    ny, nx = z.shape
    ext = [x0, x0 + nx * cell, ytop - ny * cell, ytop]
    fig = plt.figure(figsize=(15, 9.5))
    axm = fig.add_axes([0.03, 0.05, 0.58, 0.82])
    axm.imshow(terrain.hillshade(z, cell), cmap="gray", extent=ext, vmin=0.2, vmax=1.0)
    axm.imshow(z, cmap="terrain", alpha=0.35, extent=ext)
    cs = axm.contour(np.flipud(z), levels=np.arange(np.floor(np.nanmin(z)), np.nanmax(z), 1.0),
                     extent=ext, colors="k", linewidths=0.3, alpha=0.5, origin="lower")
    axm.clabel(cs, cs.levels[::5], fontsize=6, fmt="%.0f")
    if excl_geom is not None:
        for g in getattr(excl_geom, "geoms", [excl_geom]):
            if g.geom_type == "Polygon":
                axm.fill(*g.exterior.xy, facecolor="none", edgecolor="#555", hatch="////", lw=0, alpha=0.5)
    for f in feats:
        col = {"road": "#333", "rail": "#000", "ditch": "#1f77b4", "stream": "#08519c",
               "canal": "#08519c", "building": "#8B0000", "forest": "#2E7D32",
               "water": "#1E88E5", "builtup": "#999"}[f["kind"]]
        for g in getattr(f["geom"], "geoms", [f["geom"]]):
            if g.geom_type == "LineString":
                axm.plot(*g.xy, color=col, lw=1.6 if f["kind"] != "ditch" else 1.2,
                         ls="--" if f["kind"] == "ditch" else "-")
            elif g.geom_type == "Polygon":
                axm.fill(*g.exterior.xy, color=col, alpha=0.35 if f["kind"] != "builtup" else 0.15, lw=0)
    flow = np.ma.masked_less(maximum_filter(area_m2, size=3), 1000)
    cmap = LinearSegmentedColormap.from_list("flow", ["#6BAED6", "#08306B"])
    im = axm.imshow(flow, cmap=cmap, norm=LogNorm(1000, max(area_m2.max(), 1e4)), extent=ext, alpha=0.9)
    axm.imshow(np.ma.masked_equal(dep, 0), cmap="cool", extent=ext, alpha=0.8)
    for g in getattr(geom, "geoms", [geom]):
        axm.plot(*g.exterior.xy, color="#D62728", lw=2.2)
    for p in ponds:
        b = p["basin"][1]
        axm.plot(p["x"], p["y"], marker="*", ms=16, color="#FFD700", mec="k")
        axm.annotate(f"{p['id']}  {p['contributing_area_ha']} ha\n{p['storm_runoff_m3']['35mm']} m³ / 35 mm\n"
                     f"niecka 1,5 m: {b['volume_m3']:.0f} m³",
                     (p["x"], p["y"]), xytext=(8, 8), textcoords="offset points", fontsize=8,
                     bbox=dict(boxstyle="round", fc="white", alpha=0.85))
    for w in weirs:
        axm.plot(w["x"], w["y"], marker="s", ms=9, color="#00BCD4", mec="k")
        axm.annotate(f"{w['id']} ~{w['storage_m3']} m³", (w["x"], w["y"]), xytext=(6, -12),
                     textcoords="offset points", fontsize=7, color="#004D60")
    if prev_deg is not None:
        wb, shelter, u, c = windbreak(geom, prev_deg)
        axm.plot(wb[:, 0], wb[:, 1], color="#2CA02C", lw=6, solid_capstyle="round", alpha=0.9)
        axm.fill(shelter[:, 0], shelter[:, 1], color="#2CA02C", alpha=0.12)
        axm.annotate("", xy=c + u * 40, xytext=c + u * 160,
                     arrowprops=dict(arrowstyle="-|>", color="#1B5E20", lw=2.5))
    bx0, by0, bx1, by1 = geom.buffer(st["search_radius_m"] + 30).bounds
    axm.set_xlim(max(ext[0], bx0), min(ext[1], bx1)); axm.set_ylim(max(ext[2], by0), min(ext[3], by1))
    axm.set_xlabel("x EPSG:2180 [m]"); axm.set_ylabel("y [m]")
    axm.tick_params(labelsize=7)
    cb = fig.colorbar(im, ax=axm, fraction=0.03, pad=0.01)
    cb.set_label("upslope contributing area [m²] (flow lines)")

    axr = fig.add_axes([0.66, 0.50, 0.30, 0.36], projection="polar")
    axr.set_theta_zero_location("N"); axr.set_theta_direction(-1)
    if not rose.empty:
        th16 = np.radians(np.arange(16) * 22.5)
        axr.bar(th16, rose.freq * 100, width=np.radians(20), color="#4C78A8",
                alpha=0.85, label="frequency %")
        axr.bar(th16, rose.power / rose.power.max() * rose.freq.max() * 100, width=np.radians(8),
                color="#E45756", alpha=0.9, label="drying energy (∝u³)")
        axr.set_title(f"Wind · {st['wind_growing_season']['stations']}", fontsize=10, pad=14)
        axr.legend(loc="lower left", bbox_to_anchor=(-0.25, -0.18), fontsize=8, frameon=False)
        axr.tick_params(labelsize=7)
    else:
        axr.set_axis_off()
        axr.set_title("Wind data unavailable")

    s = st
    d = s["closed_depressions_in_parcel"]
    lines = [
        f"Parcel {s['parcel_id']}  ·  {s['area_ha']} ha",
        f"Elevation {s['elev_min_max_m'][0]}–{s['elev_min_max_m'][1]} m · mean slope {s['mean_slope_deg']}°",
        f"Upslope area draining INTO parcel: {s['inflow_from_upslope_ha']} ha",
        f"Closed hollows in parcel: {d['cells_m2']} m², {d['volume_m3']} m³",
        f"BDOT10k excluded {100 * s['bdot10k']['excluded_share_of_search_zone']:.0f}% of the "
        f"{s['search_radius_m']:.0f} m search zone",
    ]
    for p in s["pond_candidates"]:
        lines.append(f"{p['id']}: {p['contributing_area_ha']} ha, runoff 35 mm {p['storm_runoff_m3']['35mm']} m³, "
                     f"basin 1/1.5/2 m: " + "/".join(f"{b['volume_m3']:.0f}" for b in p["basin"]) + " m³")
    for w in s["weir_candidates"]:
        lines.append(f"{w['id']}: weir on {w['watercourse']}, slope {w['bed_slope_pct']}%, ~{w['storage_m3']} m³")
    import textwrap
    fig.text(0.645, 0.42, "\n".join(textwrap.fill(l, 62, subsequent_indent="    ") for l in lines),
             fontsize=8.2, va="top", family="monospace")
    fig.suptitle(f"Surface water flow, pond, weir and windbreak candidates — parcel {s['parcel_id']}",
                 x=0.03, ha="left", fontsize=13)
    fig.savefig(png, dpi=120)


if __name__ == "__main__":
    main()
