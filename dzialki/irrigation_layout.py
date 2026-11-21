"""Where to run a hose-reel irrigator on a parcel so that the water lands evenly on the crop and not
on roads, neighbours or in runoff (research: docs/irrigation_placement.md,
docs/knowledge-base/nawadnianie/C-rozmieszczenie.md).

Method, per parcel (EPSG:2180 polygon) and machine (flow Q, wetted radius R, hose length, sector):
  1. candidate lane directions: long axis of the minimum rotated rectangle, the longest edges,
     across the prevailing irrigation-season wind and along the contour (from a slope aspect);
  2. for each direction, lane spacing S as a share of the wetted diameter D (0.50-0.80; NRCS 442:
     65 % calm -> 60 % at 0.5-2 m/s -> 50 % at 2-4.5 m/s -> 45 % above) and a scan of lane offsets;
     the spacing is equalised so the lanes divide the field width evenly;
  3. lanes are clipped to the parcel minus a setback, split into runs of at most the hose length
     (pulled from the headland on either side) and dropped below a minimum useful length;
  4. the depth map is simulated by stamping a gun kernel along each run (2 m grid): radial profile
     k(r) ~ 1 - (r/R)^1.6, dry rear wedge of (360 - sector) degrees towards the reel, wind distortion
     (pattern drifts downwind by 0.04 R per m/s, shrinks upwind / stretches downwind by 3 % per m/s,
     overall 2 % shorter per m/s: an assumption to calibrate with catch-can tests);
  5. score = water landing on the parcel within 80-130 % of the target depth per m3 pumped, then
     fewest runs. Christiansen CU, DU (low quarter), overspray off the parcel and the share of the
     parcel left under-watered are reported for the chosen layout and for the naive one (lanes along
     the long axis at 80 % of D, no setback).
Also: application rate vs soil intake rate (runoff check), pressure change along each run from the
LiDAR heights, reel speed for a target dose, run times, and the hours per pass of the whole field.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.prepared import prep

CELL = 2.0


@dataclass
class Machine:
    flow_m3h: float = 40.0          # gun flow
    radius_m: float = 38.0          # wetted radius at the gun pressure (e.g. Komet Twin 101, 22 mm, 5 bar)
    hose_m: float = 350.0           # PE hose length (90/350 class)
    sector_deg: float = 240.0       # wetted sector; dry wedge points back at the reel / towpath
    speed_min_mh: float = 10.0
    speed_max_mh: float = 100.0
    efficiency: float = 0.75        # share of pumped water reaching the soil (drift + evaporation lost)
    gun_pressure_bar: float = 5.0


# NRCS Conservation Practice Standard 442 (Vermont 2017), towpath spacing for traveling guns,
# share of the wetted diameter by wind speed at gun height [m/s]
NRCS_SPACING = [(0.45, 0.65), (2.2, 0.60), (4.5, 0.50), (99, 0.45)]
# final intake rate [mm/h] by top-soil texture (Missouri EQ327 / NRCS NEH 15 ranges, mid values)
INTAKE_MM_H = {"pl": 38, "ps": 32, "ż": 38, "ż_p": 38, "pgl": 25, "pgm": 22, "gp": 18, "gl": 13, "gpl": 13,
               "płg": 10, "pł": 9, "płi": 8, "gs": 8, "gc": 5, "i": 4, "ip": 4, "org": 15}
SLOPE_INTAKE = [(0.05, 1.0), (0.08, 0.8), (0.12, 0.6), (0.20, 0.4), (9, 0.25)]


def nrcs_spacing(wind_ms: float) -> float:
    return next(s for w, s in NRCS_SPACING if wind_ms <= w)


def intake_rate(texture: str | None, slope: float) -> float | None:
    base = INTAKE_MM_H.get(texture or "")
    if base is None:
        return None
    return base * next(f for s, f in SLOPE_INTAKE if slope <= s)


# ------------------------------------------------------------------------------------------
def kernel(m: Machine, wind_ms: float, wind_to_deg: float, travel_deg: float, cell: float = CELL):
    """Application-rate stencil [mm/h] of a stationary gun on the grid; travel_deg = direction of gun
    movement (towards the reel). Angles: 0 = east, counter-clockwise (math convention)."""
    R = m.radius_m * max(0.6, 1 - 0.02 * wind_ms)
    n = int(math.ceil(1.5 * R / cell))
    ax = np.arange(-n, n + 1) * cell
    X, Y = np.meshgrid(ax, ax)
    wt = math.radians(wind_to_deg)
    dx, dy = X - 0.04 * wind_ms * R * math.cos(wt), Y - 0.04 * wind_ms * R * math.sin(wt)
    r = np.hypot(dx, dy)
    th = np.arctan2(dy, dx)
    Rdir = R * (1 + 0.03 * wind_ms * np.cos(th - wt))                    # stretched downwind
    k = np.clip(1 - (r / Rdir) ** 1.6, 0, None)
    # dry wedge centred on the direction of travel (the reel and hose are ahead of the gun)
    rel = np.abs((np.degrees(np.arctan2(Y, X)) - travel_deg + 180) % 360 - 180)
    k[rel < (360 - m.sector_deg) / 2] = 0
    k *= (m.flow_m3h * 1000 / (cell * cell)) / max(k.sum(), 1e-9)         # sum over cells = Q [mm m2/h]
    return k, n


def stamp_runs(runs, m: Machine, speed_mh: float, wind_ms, wind_to_deg, origin, shape, cell=CELL):
    """Depth [mm] on the grid from all runs (gun pulled along each run at speed_mh)."""
    D = np.zeros(shape)
    step = cell                                                        # gun positions every cell
    for ln in runs:
        (x0, y0), (x1, y1) = ln.coords[0], ln.coords[-1]
        L = math.hypot(x1 - x0, y1 - y0)
        travel = math.degrees(math.atan2(y1 - y0, x1 - x0))
        k, n = kernel(m, wind_ms, wind_to_deg, travel, cell)
        hours_per_step = step / speed_mh
        for s in np.arange(0, L + 1e-6, step):
            x, y = x0 + (x1 - x0) * s / L, y0 + (y1 - y0) * s / L
            ci, cj = int(round((origin[1] - y) / cell)), int(round((x - origin[0]) / cell))
            i0, j0 = ci - n, cj - n
            a0, b0 = max(i0, 0), max(j0, 0)
            a1, b1 = min(i0 + 2 * n + 1, shape[0]), min(j0 + 2 * n + 1, shape[1])
            if a1 > a0 and b1 > b0:
                D[a0:a1, b0:b1] += k[::-1][a0 - i0:a1 - i0, b0 - j0:b1 - j0] * hours_per_step
    return D * m.efficiency


def grid_for(geom, margin, cell=CELL):
    minx, miny, maxx, maxy = geom.bounds
    minx, miny, maxx, maxy = minx - margin, miny - margin, maxx + margin, maxy + margin
    nx, ny = int(math.ceil((maxx - minx) / cell)), int(math.ceil((maxy - miny) / cell))
    xs = minx + (np.arange(nx) + 0.5) * cell
    ys = maxy - (np.arange(ny) + 0.5) * cell
    pg = prep(geom)
    inside = np.array([[pg.contains(Point(x, y)) for x in xs] for y in ys])
    return (minx, maxy), (ny, nx), inside


def metrics(D, inside, target_mm):
    v = D[inside]
    tot = D.sum()
    if tot <= 0 or v.size == 0:
        return {}
    mean = v.mean()
    cu = 100 * (1 - np.abs(v - mean).sum() / (v.size * mean))
    q = np.sort(v)[: max(1, v.size // 4)]
    useful = np.minimum(v, 1.3 * target_mm)
    useful = useful[v >= 0.8 * target_mm].sum() + 0.0
    return {"cu_%": round(float(cu), 1), "du_lq_%": round(float(100 * q.mean() / mean), 1),
            "mean_depth_mm": round(float(mean), 1),
            "under_80pct_target_share_%": round(float(100 * (v < 0.8 * target_mm).mean()), 1),
            "off_parcel_share_%": round(float(100 * (1 - v.sum() / tot)), 1),
            "useful_share_%": round(float(100 * useful / tot), 1)}


# ------------------------------------------------------------------------------------------
def lane_runs(geom, theta_deg, spacing, offset, setback, m: Machine, min_len=60.0):
    """Parallel lanes at angle theta (deg, math convention) clipped to geom shrunk by setback,
    split into runs no longer than the hose (two runs from opposite headlands when needed)."""
    c = geom.centroid
    rot = affinity.rotate(geom, -theta_deg, origin=c)                 # lanes become horizontal
    inner = rot.buffer(-setback) if setback > 0 else rot
    if inner.is_empty:
        return []
    minx, miny, maxx, maxy = rot.bounds
    width = maxy - miny
    n = max(1, int(math.ceil((width - 2 * setback) / spacing))) if width > 2 * setback else 1
    ys = miny + setback + offset + np.arange(n + 1) * spacing
    runs = []
    for y in ys:
        if y > maxy:
            continue
        seg = LineString([(minx - 10, y), (maxx + 10, y)]).intersection(inner)
        parts = [seg] if isinstance(seg, LineString) else list(getattr(seg, "geoms", []))
        for p in parts:
            if not isinstance(p, LineString) or p.length < min_len:
                continue
            (xa, _), (xb, _) = p.coords[0], p.coords[-1]
            xa, xb = min(xa, xb), max(xa, xb)
            L = xb - xa
            if L <= m.hose_m:                                          # reel at the far end, gun pulled out
                pieces = [(xa, xb)]
            else:                                                      # reels at both headlands
                k = int(math.ceil(L / m.hose_m))
                cut = np.linspace(xa, xb, k + 1)
                pieces = list(zip(cut[:-1], cut[1:]))
            for a_, b_ in pieces:
                ln = LineString([(a_, y), (b_, y)])                      # gun travels a -> b (to the reel)
                runs.append(affinity.rotate(ln, theta_deg, origin=c))
    return runs


def candidate_angles(geom, wind_to_deg=None, contour_deg=None):
    mrr = geom.minimum_rotated_rectangle
    xs, ys = mrr.exterior.coords.xy
    edges = [(math.hypot(xs[i + 1] - xs[i], ys[i + 1] - ys[i]),
              math.degrees(math.atan2(ys[i + 1] - ys[i], xs[i + 1] - xs[i]))) for i in range(4)]
    long_axis = max(edges)[1] % 180
    out = {"long axis": long_axis, "short axis": (long_axis + 90) % 180}
    ex, ey = geom.exterior.coords.xy
    pe = sorted(((math.hypot(ex[i + 1] - ex[i], ey[i + 1] - ey[i]),
                  math.degrees(math.atan2(ey[i + 1] - ey[i], ex[i + 1] - ex[i])) % 180) for i in range(len(ex) - 1)),
                reverse=True)
    for i, (_, a) in enumerate(pe[:3]):
        out[f"edge {i + 1}"] = a
    if wind_to_deg is not None:
        out["across the wind"] = (wind_to_deg + 90) % 180
    if contour_deg is not None:
        out["along the contour"] = contour_deg % 180
    uniq = {}
    for k, a in out.items():                                           # merge near-duplicates (< 7 deg)
        if all(min(abs(a - b), 180 - abs(a - b)) >= 7 for b in uniq.values()):
            uniq[k] = a
    return uniq


@dataclass
class Layout:
    name: str
    theta_deg: float
    spacing_m: float
    offset_m: float
    setback_m: float
    runs: list
    metrics: dict
    speed_mh: float


def plan(geom: Polygon, m: Machine = Machine(), target_mm: float = 25.0, wind_ms: float = 2.0,
         wind_to_deg: float = 90.0, contour_deg: float | None = None, n_offsets: int = 5,
         keep_off=None) -> dict:
    """Best and naive lane layouts for one parcel. keep_off: geometry (roads, buildings, water) that
    must stay dry; it is subtracted from the area the lanes may use."""
    area = geom if keep_off is None else geom.difference(keep_off)
    D_diam = 2 * m.radius_m
    origin, shape, inside = grid_for(geom, 1.6 * m.radius_m)
    angles = candidate_angles(area, wind_to_deg, contour_deg)
    s_nrcs = nrcs_spacing(wind_ms)
    best, tried = None, 0
    for name, th in angles.items():
        for frac in sorted({0.5, s_nrcs, 0.7, 0.8}):
            S = frac * D_diam
            for setback in (0.0, 0.35 * m.radius_m):
                for off in np.linspace(0.0, 0.5, n_offsets) * S:
                    runs = lane_runs(area, th, S, off, setback, m)
                    if not runs:
                        continue
                    speed = float(np.clip(1000 * m.flow_m3h * m.efficiency / (S * target_mm),
                                          m.speed_min_mh, m.speed_max_mh))
                    D = stamp_runs(runs, m, speed, wind_ms, wind_to_deg, origin, shape)
                    met = metrics(D, inside, target_mm)
                    tried += 1
                    if not met:
                        continue
                    score = met["useful_share_%"] - 0.5 * len(runs)
                    if best is None or score > best[0]:
                        best = (score, Layout(name, th, S, off, setback, runs, met, speed), D)
    # equalised spacing: n = ceil(W / S_max) lanes, S' = W / n, lanes at S'/2 + k S' (all directions)
    for name, th in angles.items():
        rot = affinity.rotate(area, -th, origin=area.centroid)
        W = rot.bounds[3] - rot.bounds[1]
        for frac in (s_nrcs, 0.7, 0.8):
            n_l = max(1, math.ceil(W / (frac * D_diam)))
            S = W / n_l
            runs = lane_runs(area, th, S, S / 2, 0.0, m)
            if not runs:
                continue
            speed = float(np.clip(1000 * m.flow_m3h * m.efficiency / (S * target_mm), m.speed_min_mh, m.speed_max_mh))
            D = stamp_runs(runs, m, speed, wind_ms, wind_to_deg, origin, shape)
            met = metrics(D, inside, target_mm)
            tried += 1
            score = met["useful_share_%"] - 0.5 * len(runs) if met else -1e9
            if best is None or score > best[0]:
                best = (score, Layout(name + ", equalised spacing", th, S, S / 2, 0.0, runs, met, speed), D)
    # rule of thumb: lanes along the long axis, 80 % of D (calm-air maximum), first lane at S/2
    th0 = angles["long axis"]
    S0 = 0.8 * D_diam
    runs0 = lane_runs(area, th0, S0, S0 / 2, 0.0, m)
    speed0 = float(np.clip(1000 * m.flow_m3h * m.efficiency / (S0 * target_mm), m.speed_min_mh, m.speed_max_mh))
    D0 = stamp_runs(runs0, m, speed0, wind_ms, wind_to_deg, origin, shape) if runs0 else np.zeros(shape)
    naive = Layout("rule of thumb: long axis, 80 % of D, first lane at S/2", th0, S0, S0 / 2, 0.0, runs0,
                   metrics(D0, inside, target_mm), speed0)
    lay, D = best[1], best[2]
    rot = affinity.rotate(area, -lay.theta_deg, origin=area.centroid)
    width = rot.bounds[3] - rot.bounds[1]
    return {"width_across_lanes_m": round(width),"best": lay, "naive": naive, "depth": D, "depth_naive": D0, "origin": origin, "inside": inside,
            "layouts_tried": tried, "angles": angles, "nrcs_spacing_share": s_nrcs,
            "schedule": schedule(lay, m, geom.area / 1e4, target_mm)}


def schedule(lay: Layout, m: Machine, area_ha: float, target_mm: float, move_h: float = 0.75) -> dict:
    """Run times for one pass over the parcel at the chosen reel speed."""
    runs = [{"length_m": round(r.length), "hours": round(r.length / lay.speed_mh + move_h, 1)} for r in lay.runs]
    hours = sum(r["hours"] for r in runs)
    m3 = m.flow_m3h * sum(r.length / lay.speed_mh for r in lay.runs)
    return {"runs": runs, "hours_per_pass": round(hours, 1), "days_per_pass_at_20h": round(hours / 20, 1),
            "m3_per_pass": round(m3), "gross_mm_on_parcel": round(m3 / (area_ha * 10), 1),
            "net_target_mm": target_mm, "speed_mh": round(lay.speed_mh),
            "avg_rate_mm_h": round(1000 * m.flow_m3h / (m.sector_deg / 360 * math.pi * m.radius_m ** 2), 1)}


def pressure_along(run: LineString, height_at, m: Machine) -> dict:
    """Height change from the reel end to the far end of the run: 0.098 bar per m up / down."""
    (x0, y0), (x1, y1) = run.coords[0], run.coords[-1]
    z0, z1 = height_at(x0, y0), height_at(x1, y1)
    if not (np.isfinite(z0) and np.isfinite(z1)):
        return {}
    dz = z0 - z1                                                       # gun end minus reel end
    return {"dz_m": round(float(dz), 1), "gun_pressure_change_bar": round(float(-0.098 * dz), 2)}


def to_dict(lay: Layout) -> dict:
    d = asdict(lay)
    d["runs"] = [[list(map(lambda v: round(v, 1), r.coords[0])), list(map(lambda v: round(v, 1), r.coords[-1]))]
                 for r in lay.runs]
    return d
