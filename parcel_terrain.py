"""Where does water flow on a parcel, where could a pond or a windbreak go?

    uv run --no-sync python parcel_terrain.py 260305_5.0022.271/2

Inputs: ULDK parcel, GUGiK 1 m LiDAR terrain model (NMT, open-data sheets), IMGW hourly wind.
Outputs: data/terrain/<parcel>.png and <parcel>.json
"""
from __future__ import annotations

import argparse
import io
import json
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.path import Path as MPath
from shapely import wkt
from shapely.geometry import Point

from dzialki import sources, terrain

OUT = Path("data/terrain")
HOURLY = ("https://danepubliczne.imgw.pl/data/dane_pomiarowo_obserwacyjne/"
          "dane_meteorologiczne/terminowe/synop/")
CN = 78            # SCS curve number: row crops, straight rows, hydrologic group B/C (loess)
STORMS = [20, 35, 50]   # mm/day: frequent, ~yearly, ~5-10-yearly daily maxima in S Poland
TREE_H = 10.0      # windbreak height [m]


def hourly_wind(stations=(566, 570), years=(2023, 2024, 2025), months=range(4, 8)):
    rows = []
    for s in stations:
        for y in years:
            raw = sources.cached_get(f"{HOURLY}{y}/{y}_{s}_s.zip", binary=True)
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                name = [n for n in z.namelist() if n.startswith("s_t_")][0]
                df = pd.read_csv(z.open(name), header=None, encoding="cp1250",
                                 usecols=[3, 23, 25], low_memory=False)
            df.columns = ["month", "dir", "speed"]
            rows.append(df)
    w = pd.concat(rows)
    w = w[w.month.isin(list(months)) & w.speed.notna() & w.dir.notna() & (w.speed > 0)]
    w = w[(w.dir > 0) & (w.dir <= 360)]
    sectors = ((w.dir % 360) / 22.5 + 0.5).astype(int) % 16
    rose = w.groupby(sectors).agg(freq=("speed", "size"), mean=("speed", "mean"))
    rose["freq"] /= rose.freq.sum()
    rose = rose.reindex(range(16), fill_value=0)
    rose["power"] = rose.freq * rose["mean"] ** 3        # drying/erosive wind energy ∝ u³
    return rose, float(w.speed.mean())


def raster_mask(geom, x0, ytop, cell, shape):
    ny, nx = shape
    xs = x0 + (np.arange(nx) + 0.5) * cell
    ys = ytop - (np.arange(ny) + 0.5) * cell
    X, Y = np.meshgrid(xs, ys)
    m = np.zeros(shape, bool)
    polys = getattr(geom, "geoms", [geom])
    for p in polys:
        m |= MPath(np.asarray(p.exterior.coords)).contains_points(
            np.c_[X.ravel(), Y.ravel()]).reshape(shape)
    return m, X, Y


def pick_ponds(acc, dep, mask_zone, X, Y, cell, slope_s, rec, n=3, min_sep=60.0, max_slope=6.0):
    """Candidate pond cells: largest contributing area on gentle ground (smoothed slope
    < max_slope) inside the search zone; one per flow path, spaced apart."""
    cand = np.where(mask_zone & (slope_s < max_slope), acc, 0).ravel()
    recf = rec.ravel()
    used = set()
    order = np.argsort(-cand)
    picks = []
    for i in order[:20000]:
        if cand[i] < 200:          # < 0.02 ha contributing area: not worth it
            break
        x, y = X.ravel()[i], Y.ravel()[i]
        if i in used:
            continue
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parcel_id", nargs="?", default="260305_5.0022.271/2")
    ap.add_argument("--buffer", type=float, default=300.0)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    rows = sources._uldk({"request": "GetParcelById", "id": a.parcel_id, "result": "geom_wkt", "srid": "2180"})
    geom = wkt.loads(rows[0].split(";", 1)[1])
    z, x0, ytop, cell, meta = terrain.load_dem(geom.bounds, a.buffer)
    t1 = time.time()
    filled = terrain.priority_flood(z)
    rec, acc = terrain.d8_flow(filled, cell)
    t2 = time.time()
    dep = np.where(np.isnan(z), 0, filled - np.nan_to_num(z, nan=filled.min()))
    dep[dep < 0.02] = 0                                   # ignore epsilon / noise
    slope = terrain.slope_deg(z, cell)
    area_m2 = acc * cell * cell
    twi = np.log(area_m2 / cell / np.tan(np.radians(np.maximum(slope, 0.1))))

    pmask, X, Y = raster_mask(geom, x0, ytop, cell, z.shape)
    zone, _, _ = raster_mask(geom.buffer(15), x0, ytop, cell, z.shape)

    # water entering the parcel from upslope: outside cells whose receiver is inside
    recf, pm = rec.ravel(), pmask.ravel()
    entering = (~pm) & (recf >= 0) & pm[np.clip(recf, 0, None)]
    inflow_area_ha = float(area_m2.ravel()[entering].sum() / 1e4)
    leaving = pm & ((recf < 0) | ~pm[np.clip(recf, 0, None)])
    outflow_area_ha = float(area_m2.ravel()[leaving].sum() / 1e4)
    parcel_ha = geom.area / 1e4

    # ponds
    from scipy.ndimage import uniform_filter
    slope_s = uniform_filter(np.nan_to_num(slope), size=max(3, int(10 / cell)))
    picks = pick_ponds(area_m2, dep, zone, X, Y, cell, slope_s, rec)
    ponds = []
    for k, (x, y, i) in enumerate(picks, 1):
        ca_ha = area_m2.ravel()[i] / 1e4
        vols = {f"{p}mm": round(terrain.scs_runoff_mm(p, CN) / 1000 * ca_ha * 1e4, 1) for p in STORMS}
        ponds.append({"id": f"P{k}", "x": round(x, 1), "y": round(y, 1),
                      "contributing_area_ha": round(ca_ha, 2), "storm_runoff_m3": vols,
                      "local_slope_deg": round(float(slope_s.ravel()[i]), 1),
                      "in_parcel": bool(geom.contains(Point(x, y)))})
    dep_in = dep[pmask]
    depression = {"cells_m2": int((dep_in > 0).sum() * cell * cell),
                  "volume_m3": round(float(dep_in.sum() * cell * cell), 1),
                  "max_depth_m": round(float(dep_in.max()) if dep_in.size else 0, 2)}

    # wind
    rose, mean_u = hourly_wind()
    prev = int(rose.power.idxmax())
    prev_deg = prev * 22.5
    t3 = time.time()

    stats = {
        "parcel_id": a.parcel_id, "area_ha": round(parcel_ha, 3), "dem": meta["sheets"],
        "elev_min_max_m": [round(float(np.nanmin(z[pmask])), 1), round(float(np.nanmax(z[pmask])), 1)],
        "mean_slope_deg": round(float(np.nanmean(slope[pmask])), 1),
        "inflow_from_upslope_ha": round(inflow_area_ha, 2),
        "total_area_leaving_parcel_ha": round(outflow_area_ha, 2),
        "closed_depressions_in_parcel": depression,
        "storm_runoff_mm_CN78": {f"{p}mm": round(terrain.scs_runoff_mm(p, CN), 1) for p in STORMS},
        "pond_candidates": ponds,
        "wind_growing_season": {"prevailing_from_deg": prev_deg, "mean_speed_ms": round(mean_u, 2),
                                "stations": "Kraków-Balice, Kielce-Suków 2023-25 Apr-Jul"},
        "timing_s": {"data": round(t1 - t0, 1), "flow": round(t2 - t1, 1), "wind+rest": round(t3 - t2, 1)},
    }
    name = a.parcel_id.replace("/", "_")
    (OUT / f"{name}.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2))
    figure(z, x0, ytop, cell, geom, area_m2, dep, slope, twi, ponds, rose, prev_deg, stats, OUT / f"{name}.png")
    print(json.dumps(stats, ensure_ascii=False, indent=1))


def figure(z, x0, ytop, cell, geom, area_m2, dep, slope, twi, ponds, rose, prev_deg, st, png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LogNorm

    ny, nx = z.shape
    ext = [x0, x0 + nx * cell, ytop - ny * cell, ytop]
    fig = plt.figure(figsize=(15, 9.5))
    axm = fig.add_axes([0.03, 0.05, 0.58, 0.82])
    hs = terrain.hillshade(z, cell)
    axm.imshow(hs, cmap="gray", extent=ext, vmin=0.2, vmax=1.0)
    axm.imshow(z, cmap="terrain", alpha=0.35, extent=ext)
    cs = axm.contour(np.flipud(z), levels=np.arange(np.floor(np.nanmin(z)), np.nanmax(z), 1.0),
                     extent=ext, colors="k", linewidths=0.3, alpha=0.5, origin="lower")
    axm.clabel(cs, cs.levels[::5], fontsize=6, fmt="%.0f")
    from scipy.ndimage import maximum_filter
    from matplotlib.colors import LinearSegmentedColormap
    flow = np.ma.masked_less(maximum_filter(area_m2, size=3), 1000)   # widen lines for visibility
    cmap = LinearSegmentedColormap.from_list("flow", ["#6BAED6", "#08306B"])
    im = axm.imshow(flow, cmap=cmap, norm=LogNorm(1000, max(area_m2.max(), 1e4)), extent=ext, alpha=0.95)
    axm.imshow(np.ma.masked_equal(dep, 0), cmap="cool", extent=ext, alpha=0.8)
    for g in getattr(geom, "geoms", [geom]):
        xs, ys = g.exterior.xy
        axm.plot(xs, ys, color="#D62728", lw=2.2)
    for p in ponds:
        axm.plot(p["x"], p["y"], marker="*", ms=16, color="#FFD700", mec="k")
        axm.annotate(f"{p['id']}  {p['contributing_area_ha']} ha\n{p['storm_runoff_m3']['35mm']} m³ / 35 mm storm",
                     (p["x"], p["y"]), xytext=(8, 8), textcoords="offset points", fontsize=8,
                     bbox=dict(boxstyle="round", fc="white", alpha=0.85))
    # windbreak: line perpendicular to prevailing wind on the windward side of the parcel
    th = np.radians(prev_deg)                     # wind FROM this bearing
    u = np.array([np.sin(th), np.cos(th)])        # unit vector pointing upwind
    perp = np.array([u[1], -u[0]])
    c = np.array(geom.centroid.coords[0])
    pts = np.asarray(geom.exterior.coords if hasattr(geom, "exterior") else geom.geoms[0].exterior.coords)
    off = (pts - c) @ u
    base = c + u * (off.max() + 5)
    half = max(np.ptp((pts - c) @ perp) / 2 + 20, 60)
    wb = np.array([base - perp * half, base + perp * half])
    axm.plot(wb[:, 0], wb[:, 1], color="#2CA02C", lw=6, solid_capstyle="round", alpha=0.9)
    prot = 15 * TREE_H
    poly = np.array([wb[0], wb[1], wb[1] - u * prot, wb[0] - u * prot])
    axm.fill(poly[:, 0], poly[:, 1], color="#2CA02C", alpha=0.12)
    axm.annotate(f"windbreak (H≈{TREE_H:.0f} m)\nshelter ≈15H = {prot:.0f} m", wb[1], xytext=(5, -25),
                 textcoords="offset points", fontsize=8, color="#1B5E20")
    axm.annotate("", xy=c + u * 40, xytext=c + u * 160,
                 arrowprops=dict(arrowstyle="-|>", color="#1B5E20", lw=2.5))
    bx0, by0, bx1, by1 = geom.buffer(180).bounds
    axm.set_xlim(max(ext[0], bx0), min(ext[1], bx1)); axm.set_ylim(max(ext[2], by0), min(ext[3], by1))
    axm.set_xlabel("x EPSG:2180 [m]"); axm.set_ylabel("y [m]")
    axm.tick_params(labelsize=7)
    cb = fig.colorbar(im, ax=axm, fraction=0.03, pad=0.01)
    cb.set_label("upslope contributing area [m²] (flow lines)")

    # wind rose
    axr = fig.add_axes([0.66, 0.50, 0.30, 0.36], projection="polar")
    axr.set_theta_zero_location("N"); axr.set_theta_direction(-1)
    th16 = np.radians(np.arange(16) * 22.5)
    axr.bar(th16, rose.freq * 100, width=np.radians(20), color="#4C78A8", alpha=0.85, label="frequency %")
    axr.bar(th16, rose.power / rose.power.max() * rose.freq.max() * 100, width=np.radians(8),
            color="#E45756", alpha=0.9, label="drying energy (∝u³)")
    axr.set_title("Wind, Apr–Jul 2023-25 (IMGW hourly)", fontsize=10, pad=14)
    axr.legend(loc="lower left", bbox_to_anchor=(-0.25, -0.18), fontsize=8, frameon=False)
    axr.tick_params(labelsize=7)

    # summary text
    s = st
    dep = s["closed_depressions_in_parcel"]
    lines = [
        f"Parcel {s['parcel_id']}  ·  {s['area_ha']} ha",
        f"DEM: {', '.join(f'{g} ({y}, {src}, {res})' for g, y, src, res in s['dem'])}",
        f"Elevation {s['elev_min_max_m'][0]}–{s['elev_min_max_m'][1]} m · mean slope {s['mean_slope_deg']}°",
        f"Upslope area draining INTO parcel: {s['inflow_from_upslope_ha']} ha",
        f"Closed hollows in parcel: {dep['cells_m2']} m², {dep['volume_m3']} m³, max {dep['max_depth_m']} m",
        f"Storm runoff (SCS CN {CN}): " + ", ".join(f"{k}: {v} mm" for k, v in s['storm_runoff_mm_CN78'].items()),
        f"Prevailing drying wind from {s['wind_growing_season']['prevailing_from_deg']:.0f}°, "
        f"mean {s['wind_growing_season']['mean_speed_ms']} m/s",
    ]
    for p in s["pond_candidates"]:
        lines.append(f"{p['id']}: {p['contributing_area_ha']} ha catchment, slope {p['local_slope_deg']}°, "
                     f"runoff 20/35/50 mm → {p['storm_runoff_m3']['20mm']}/{p['storm_runoff_m3']['35mm']}/"
                     f"{p['storm_runoff_m3']['50mm']} m³{'' if p['in_parcel'] else ' (edge)'}")
    import textwrap
    wrapped = "\n".join(textwrap.fill(l, 62, subsequent_indent="    ") for l in lines)
    fig.text(0.645, 0.42, wrapped, fontsize=8.2, va="top", family="monospace")
    fig.suptitle(f"Surface water flow, pond and windbreak candidates — parcel {s['parcel_id']}",
                 x=0.03, ha="left", fontsize=13)
    fig.savefig(png, dpi=120)


if __name__ == "__main__":
    main()
