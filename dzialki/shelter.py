"""Wind shelter of a field by existing obstacles (BDOT10k) and where new tree rows would help.

Obstacles (BDOT10k, heights ASSUMED from attributes):
  buildings BUBD_A: 3 m per storey + 2 m roof (>= 4 m)                      solid
  forest PTLZ_A: 'las' 20 m, 'zadrzewienie' 12 m, 'zagajnik' (young) 6 m   dense
  orchards PTUT_A 'sad' 4 m                                                 porous
  tree rows OIPR_L ('szpaler', 'żywopłot') 12 / 2.5 m; single trees OIPR_P 12 m, r 5 m   porous
Wind reduction behind a barrier of height H at distance x (relative to open-field wind), shapes after
the shelterbelt literature (e.g. Brandle, Hodges & Zhou 2004, Agroforestry Systems 61:65-78; Cornelis &
Gabriels 2005): porous rows ~50 % at 1-6 H, fading to 0 at 15 H; solid/dense barriers ~60 % up to 4 H,
fading to 0 at 10 H. Directions are weighted by their share of growing-season wind power (IMGW).
"""
from __future__ import annotations

import io
import zipfile

import numpy as np
import shapefile
from shapely.geometry import LineString, Point, box, shape

from . import bdot

CELL = 4.0
NEW_ROW_H = 10.0                    # proposed tree row height [m] (mature mixed row)


def reduction(x_over_h, kind):
    """Relative wind-speed reduction (0..1) at x/H downwind; kind 1 = solid/dense, 2 = porous."""
    r = np.zeros_like(x_over_h, dtype=float)
    dense = kind == 1
    xd = x_over_h
    r = np.where(dense & (xd <= 4), 0.6, r)
    r = np.where(dense & (xd > 4) & (xd < 10), 0.6 * (10 - xd) / 6, r)
    por = kind == 2
    r = np.where(por & (xd < 1), 0.3 + 0.2 * xd, r)
    r = np.where(por & (xd >= 1) & (xd <= 6), 0.5, r)
    r = np.where(por & (xd > 6) & (xd < 15), 0.5 * (15 - xd) / 9, r)
    return np.where(x_over_h > 0, r, 0.0)


def load_obstacles(teryt_powiat: str, window) -> list[dict]:
    """Buildings, forests, orchards, tree rows and trees with an estimated height."""
    win = window if hasattr(window, "bounds") else box(*window)
    out = []
    with zipfile.ZipFile(bdot.powiat_zip(teryt_powiat)) as z:
        for code in ("BUBD_A", "PTLZ_A", "PTUT_A", "OIPR_L", "OIPR_P"):
            names = {e: bdot._member(z, code, e) for e in ("shp", "shx", "dbf")}
            if not all(names.values()):
                continue
            r = shapefile.Reader(shp=io.BytesIO(z.read(names["shp"])), shx=io.BytesIO(z.read(names["shx"])),
                                 dbf=io.BytesIO(z.read(names["dbf"])), encoding="utf-8")
            fields = [f[0] for f in r.fields[1:]]
            for sr in r.iterShapeRecords(bbox=win.bounds):
                g = shape(sr.shape.__geo_interface__)
                if g.is_empty or not g.intersects(win):
                    continue
                rec = dict(zip(fields, sr.record))
                rodzaj = str(rec.get("RODZAJ") or "").lower()
                if code == "BUBD_A":
                    try:
                        st = int(rec.get("LICZ_KONDY") or 1)
                    except ValueError:
                        st = 1
                    h, kind = max(3.0 * st + 2.0, 4.0), 1
                    label = f"{rec.get('FSBUD') or rec.get('FOBUD') or 'budynek'} ({st} kond.)"
                elif code == "PTLZ_A":
                    h = 6.0 if "zagajnik" in rodzaj else 12.0 if "zadrzew" in rodzaj else \
                        15.0 if "mały" in rodzaj else 20.0
                    kind, label = 1, rodzaj or "las"
                elif code == "PTUT_A":
                    if "sad" not in rodzaj:
                        continue
                    h, kind, label = 4.0, 2, "sad"
                elif code == "OIPR_L":
                    if "szpaler" in rodzaj or "aleja" in rodzaj:
                        h, kind, label = 12.0, 2, rodzaj
                    elif "żywopłot" in rodzaj or "zywoplot" in rodzaj:
                        h, kind, label = 2.5, 2, rodzaj
                    else:
                        continue
                    g = g.buffer(2.0)
                else:  # OIPR_P single tree / group
                    h, kind, label = 12.0, 2, rodzaj or "drzewo"
                    g = g.buffer(5.0)
                out.append({"layer": code, "geom": g, "height_m": h, "kind": kind, "label": label})
    return out


def rasterize(obstacles, bounds, cell=CELL):
    from rasterio.features import rasterize as rz
    from rasterio.transform import from_origin
    x0, y0, x1, y1 = bounds
    nx, ny = int(np.ceil((x1 - x0) / cell)), int(np.ceil((y1 - y0) / cell))
    tr = from_origin(x0, y1, cell, cell)
    H = np.zeros((ny, nx)); K = np.zeros((ny, nx), int)
    for o in sorted(obstacles, key=lambda o: o["height_m"]):            # taller drawn last
        m = rz([(o["geom"], 1)], out_shape=(ny, nx), transform=tr, fill=0, all_touched=True).astype(bool)
        H[m] = o["height_m"]; K[m] = o["kind"]
    xs = x0 + (np.arange(nx) + 0.5) * cell; ys = y1 - (np.arange(ny) + 0.5) * cell
    X, Y = np.meshgrid(xs, ys)
    return H, K, X, Y


def _shift(A, dr, dc, fill=0):
    """B[r, c] = A[r + dr, c + dc] (no wrap)."""
    B = np.full_like(A, fill)
    ny, nx = A.shape
    rs = slice(max(-dr, 0), min(ny - dr, ny)); cs = slice(max(-dc, 0), min(nx - dc, nx))
    rs2 = slice(max(dr, 0), min(ny + dr, ny)); cs2 = slice(max(dc, 0), min(nx + dc, nx))
    B[rs, cs] = A[rs2, cs2]
    return B


def sector_shelter(H, K, cell, from_deg):
    """Wind reduction field for wind FROM from_deg (0 = N, clockwise), max over upwind obstacles."""
    th = np.radians(from_deg)
    ux, uy = np.sin(th), np.cos(th)                       # pointing upwind
    R = np.zeros_like(H)
    dmax = min(15 * H.max(), 450) if H.max() > 0 else 0
    for d in np.arange(cell, dmax + cell, cell):
        dc, dr = int(round(d * ux / cell)), int(round(-d * uy / cell))
        Hs, Ks = _shift(H, dr, dc), _shift(K, dr, dc)
        ok = Hs > 0
        if not ok.any():
            continue
        r = np.zeros_like(H, dtype=float)
        r[ok] = reduction(d / Hs[ok], Ks[ok])
        R = np.maximum(R, r)
    R[H > 0] = 0.0                                        # obstacle cells themselves
    return R


def segment_shelter(px, py, seg, sectors, h=NEW_ROW_H):
    """Reduction at points (px, py) from a porous row along segment seg for each sector -> [n_sec, n_pts]."""
    (ax, ay), (bx, by) = seg
    ex, ey = bx - ax, by - ay
    out = np.zeros((len(sectors), len(px)))
    for i, deg in enumerate(sectors):
        th = np.radians(deg); ux, uy = np.sin(th), np.cos(th)
        # p + t u = a + s e  ->  [u, -e] [t, s]^T = a - p
        det = ux * (-ey) - uy * (-ex)
        if abs(det) < 1e-9:
            continue
        rx, ry = ax - px, ay - py
        t = (rx * (-ey) - ry * (-ex)) / det
        s = (ux * ry - uy * rx) / det
        hit = (t > 0) & (s >= 0) & (s <= 1)
        out[i, hit] = reduction(t[hit] / h, np.full(hit.sum(), 2))
    return out


def boundary_segments(geom, length=25.0):
    ring = geom.exterior if hasattr(geom, "exterior") else max(geom.geoms, key=lambda g: g.area).exterior
    n = max(int(ring.length // length), 4)
    pts = [ring.interpolate(i * ring.length / n).coords[0] for i in range(n + 1)]
    return [(pts[i], pts[i + 1]) for i in range(n)]


def plan_rows(geom, obstacles, rose, min_gain_per_100m=0.02, rel_to_best=0.5, max_share_of_perimeter=0.6):
    """Existing shelter + greedy choice of new tree rows on the field edge.

    Returns dict with sector weights, existing/new shelter fields, per-segment status and summary."""
    view = geom.buffer(450)
    H, K, X, Y = rasterize(obstacles, view.bounds)
    sectors = (rose.index.to_numpy(float) * 22.5)
    w = rose.power.to_numpy(float); w = w / w.sum()
    inside = np.array([geom.contains(Point(x, y)) for x, y in zip(X.ravel(), Y.ravel())]).reshape(X.shape) & (H == 0)
    R_ex = np.stack([sector_shelter(H, K, CELL, s) for s in sectors])           # [n_sec, ny, nx]
    px, py = X[inside], Y[inside]
    Rin = R_ex[:, inside]                                                       # [n_sec, n_pts]
    W = lambda Rp: float((w[:, None] * Rp).sum(0).mean())                       # field mean weighted reduction
    W_ex = W(Rin)
    segs = boundary_segments(geom)
    obst_union = None
    from shapely.ops import unary_union
    if obstacles:
        obst_union = unary_union([o["geom"] for o in obstacles])
    info = []
    cand = {}
    centroid = np.array(geom.centroid.coords[0])
    for k, sg in enumerate(segs):
        ls = LineString(sg)
        mid = np.array(ls.interpolate(0.5, normalized=True).coords[0])
        # outward normal and exposure to drying wind from that side
        tx, ty = np.array(sg[1]) - np.array(sg[0]); nrm = np.array([ty, -tx]) / max(np.hypot(tx, ty), 1e-9)
        if np.dot(nrm, mid - centroid) < 0:
            nrm = -nrm
        up = np.stack([np.sin(np.radians(sectors)), np.cos(np.radians(sectors))], 1)
        exposure = float((w * np.clip(up @ nrm, 0, None)).sum())
        # existing shelter just inside this edge, for winds coming over it
        pin = mid - nrm * 6
        c = int((pin[0] - X[0, 0]) / CELL); r = int((Y[0, 0] - pin[1]) / CELL)
        r = min(max(r, 0), X.shape[0] - 1); c = min(max(c, 0), X.shape[1] - 1)
        facing = np.clip(up @ nrm, 0, None) * w
        ex_edge = float((facing * R_ex[:, r, c]).sum() / max(facing.sum(), 1e-9))
        blocked = obst_union is not None and ls.buffer(3).intersects(obst_union) and \
            ls.buffer(3).intersection(obst_union).area > 0.5 * ls.buffer(3).area
        info.append({"seg": sg, "length_m": ls.length, "exposure": exposure, "existing_shelter": ex_edge,
                     "blocked": blocked, "status": None})
        if not blocked and exposure >= 0.1:
            cand[k] = segment_shelter(px, py, sg, sectors)
    # greedy selection
    R_cur = Rin.copy()
    chosen, total, first_gain = [], 0.0, None
    perim = sum(i["length_m"] for i in info)
    while cand:
        best, best_gain = None, 0.0
        for k, Rs in cand.items():
            g = (W(np.maximum(R_cur, Rs)) - W(R_cur)) * 100 / info[k]["length_m"]
            if g > best_gain:
                best, best_gain = k, g
        first_gain = best_gain if first_gain is None else first_gain
        # stop at diminishing returns: below half the best segment's gain or an absolute floor
        if (best is None or best_gain < max(min_gain_per_100m, rel_to_best * first_gain)
                or total + info[best]["length_m"] > max_share_of_perimeter * perim):
            break
        R_cur = np.maximum(R_cur, cand.pop(best))
        chosen.append(best); total += info[best]["length_m"]
        info[best]["status"] = "proposed"
        info[best]["gain_pp_per_100m"] = round(100 * best_gain, 2)
    for i in info:
        if i["status"]:
            continue
        if i["blocked"]:
            i["status"] = "existing obstacle on this edge"
        elif i["existing_shelter"] >= 0.25:
            i["status"] = "already sheltered"
        elif i["exposure"] < 0.1:
            i["status"] = "little drying wind from this side"
        else:
            i["status"] = "optional (small extra benefit)"
    R_new_grid = np.zeros_like(H)
    Wgrid_ex = (w[:, None, None] * R_ex).sum(0)
    Wgrid_new = Wgrid_ex.copy()
    Wgrid_new[inside] = (w[:, None] * R_cur).sum(0)
    return {"H": H, "K": K, "X": X, "Y": Y, "inside": inside, "sectors": sectors, "weights": w,
            "W_existing": W_ex, "W_with_rows": W(R_cur), "segments": info, "new_length_m": total,
            "Wgrid_existing": Wgrid_ex, "Wgrid_new": Wgrid_new}


def wind_factor(W: float) -> float:
    """Multiplier for open-field wind speed over the field (power-weighted mean reduction)."""
    return 1.0 - W
