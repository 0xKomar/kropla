"""Water flow under the surface of a parcel: recharge through the soil and groundwater flow direction.

    uv run --no-sync python subsurface_flow.py [parcel_id]       # default: vegetables on Skalbmierz loess

A  map:   groundwater surface (head, m a.s.l.) from the head model on the LiDAR grid, smoothed; arrows =
          direction of groundwater flow (down the head gradient); thin lines = surface flow paths
B  cross-section along the groundwater flow direction through the parcel: ground (LiDAR), soil layers
          from the 1:5000 soil map (0-2.5 m), water table with its +-2.1 m error band, vertical recharge
          and lateral groundwater flow
C  recharge: water draining below the root zone, by month and by year (drought water balance for the
          parcel's soil and declared crop, real weather 2005-2025)
Limits: the head model follows the main aquifer (perched shallow water is not represented); aquifer
permeability is unknown, so flow DIRECTION is shown, not speed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter
from shapely.geometry import LineString, Point

from dzialki import drought as dr, groundwater as gw, sources, terrain
from drought_causes import weather_series
import parcel_terrain as pt
import pond_supply as ps

OUT = Path("data/subsurface"); OUT.mkdir(parents=True, exist_ok=True)
DEFAULT = "260305_5.0010.417/2"
YEARS = list(range(2005, 2026))
TEX_COL = {1: "#F2E2A0", 2: "#E3C77A", 3: "#B58B5A", 4: "#7A5235"}   # SMSR category colours


def head_grid(terr):
    """Smoothed water table (groundwater.smoothed_water_table, Gaussian 500 m) around the parcel."""
    X, Y, Z, Hs, D = gw.smoothed_water_table(terr["geom"].bounds)
    return X, Y, Z, Hs, D


def section_line(terr, X, Y, Hs, half_len=None):
    """Straight line through the parcel centroid along the mean groundwater flow direction."""
    gy, gx = np.gradient(Hs, Y[1, 0] - Y[0, 0], X[0, 1] - X[0, 0])      # d/dy (northing), d/dx (easting)
    c = terr["geom"].centroid
    near = np.hypot(X - c.x, Y - c.y) < 150
    vx, vy = -np.nanmean(gx[near]), -np.nanmean(gy[near])          # downhill of the head surface
    n = np.hypot(vx, vy); vx, vy = vx / n, vy / n
    vb = terr["view"].bounds
    L = half_len or 0.5 * min(vb[2] - vb[0], vb[3] - vb[1]) - 10
    return LineString([(c.x - vx * L, c.y - vy * L), (c.x + vx * L, c.y + vy * L)]), (vx, vy)


def sample_grid(Xg, Yg, A, pts):
    x0, dx = Xg[0, 0], Xg[0, 1] - Xg[0, 0]
    y0, dy = Yg[0, 0], Yg[1, 0] - Yg[0, 0]
    c = np.clip(np.round((pts[:, 0] - x0) / dx).astype(int), 0, A.shape[1] - 1)
    r = np.clip(np.round((pts[:, 1] - y0) / dy).astype(int), 0, A.shape[0] - 1)
    return A[r, c]


def recharge(par, w):
    P = pd.DataFrame([{k: par[k] for k in ("layers", "crop_group", "slope", "wtd_m")}])
    S = dr.daily_states(P, w)
    d = pd.DataFrame({"drain": S["drain"][0], "eta": S["eta"][0], "runoff": S["runoff"][0],
                      "rain": w.precip.to_numpy()}, index=w.index)
    d = d[d.index.year.isin(YEARS)]
    yr = d.groupby(d.index.year).sum()
    mon = d.groupby(d.index.month).sum() / len(YEARS)
    return yr, mon


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parcel", nargs="?", default=DEFAULT)
    pid = ap.parse_args().parcel
    terr = pt.analyze(pid, geom=ps.known_geometry(pid))
    par = ps.parcel_inputs(pid, terr)
    w, stations = weather_series(par["lat"], par["lon"], [2004] + YEARS, par["alt"])
    X, Y, Z, Hs, D = head_grid(terr)
    line, (vx, vy) = section_line(terr, X, Y, Hs)
    # section samples
    g = terr["grid"]
    dist = np.arange(0, line.length, 2.0)
    pts = np.array([line.interpolate(s).coords[0] for s in dist])
    col = ((pts[:, 0] - g["x0"]) / g["cell"]).astype(int); row = ((g["ytop"] - pts[:, 1]) / g["cell"]).astype(int)
    zsec = g["z"][np.clip(row, 0, g["z"].shape[0] - 1), np.clip(col, 0, g["z"].shape[1] - 1)]
    hsec = np.minimum(sample_grid(X, Y, Hs, pts), zsec)
    soils = []
    for s in np.arange(20, line.length, 40.0):
        x, y = line.interpolate(s).coords[0]
        try:
            info = sources.soil_at(x, y) or {}
            L = dr.profile_from_soil_map(info.get("textures"), info.get("markers"))
        except Exception:
            L = None
        soils.append((s, L))
    inside = [Point(p).within(terr["geom"]) for p in pts]
    yr, mon = recharge(par, w)
    c = terr["geom"].centroid
    near = np.hypot(X - c.x, Y - c.y) < 150
    gy_, gx_ = np.gradient(Hs, Y[1, 0] - Y[0, 0], X[0, 1] - X[0, 0])
    gradient = float(np.nanmean(np.hypot(gx_, gy_)[near]))
    ins_grid = np.array([terr["geom"].contains(Point(x, y)) for x, y in zip(X.ravel(), Y.ravel())]).reshape(X.shape)
    res = {"parcel_id": pid, "crop": par["crop_code"], "soil": par["layers"],
           "groundwater_flow_toward_deg": round(float(np.degrees(np.arctan2(vx, vy)) % 360)),
           "head_gradient_m_per_km": round(1000 * gradient, 1),
           "depth_to_water_under_parcel_m": round(float(np.nanmedian(D[ins_grid])), 1),
           "depth_range_under_parcel_m": [round(float(np.nanmin(D[ins_grid])), 1), round(float(np.nanmax(D[ins_grid])), 1)],
           "water_table_smoothing_m": gw.GW_SMOOTH_M,
           "recharge_mm_per_year": {"mean": round(float(yr.drain.mean())), "min": round(float(yr.drain.min())),
                                    "max": round(float(yr.drain.max()))},
           "recharge_share_of_rain_%": round(100 * float(yr.drain.sum() / yr.rain.sum()), 1),
           "recharge_Nov_Mar_share_%": round(100 * float(mon.loc[[11, 12, 1, 2, 3], "drain"].sum() / mon.drain.sum())),
           "weather": stations}
    (OUT / f"{pid.replace('/', '_')}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    figure(terr, X, Y, D, Hs, line, dist, zsec, hsec, soils, inside, yr, mon, res,
           OUT / f"{pid.replace('/', '_')}.png")


def figure(terr, X, Y, D, Hs, line, dist, zsec, hsec, soils, inside, yr, mon, res, png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, LogNorm
    from matplotlib.patches import Patch
    from scipy.ndimage import maximum_filter
    g = terr["grid"]; z, x0, ytop, cell = g["z"], g["x0"], g["ytop"], g["cell"]
    ny, nx = z.shape
    ext = [x0, x0 + nx * cell, ytop - ny * cell, ytop]
    vb = terr["view"].bounds
    fig = plt.figure(figsize=(18, 11))
    # --- A map ---
    a = fig.add_axes([0.03, 0.40, 0.40, 0.52])
    a.imshow(terrain.hillshade(z, cell), cmap="gray", extent=ext, vmin=0.25, vmax=1.0)
    cs = a.contour(X, Y, Hs, levels=np.arange(np.floor(np.nanmin(Hs)), np.nanmax(Hs), 1.0), colors="#08519C",
                   linewidths=0.9)
    a.clabel(cs, fontsize=7, fmt="%.0f m")
    a.contourf(X, Y, D, levels=[-1, 1.0], colors=["#41AB5D"], alpha=0.45)      # water table at the surface
    gy, gx = np.gradient(Hs, Y[1, 0] - Y[0, 0], X[0, 1] - X[0, 0])
    k = 3
    U, V = -gx[::k, ::k], -gy[::k, ::k]
    nrm = np.hypot(U, V) + 1e-9
    a.quiver(X[::k, ::k], Y[::k, ::k], U / nrm, V / nrm, color="#08306B", scale=28, width=0.003, alpha=0.8)
    flow = np.ma.masked_less(maximum_filter(g["area_m2"], size=3), 3000)
    a.imshow(flow, cmap=LinearSegmentedColormap.from_list("f", ["#C6DBEF", "#6BAED6"]),
             norm=LogNorm(3000, max(g["area_m2"].max(), 1e4)), extent=ext, alpha=0.6)
    gg = terr["geom"]
    for p in getattr(gg, "geoms", [gg]):
        a.plot(*p.exterior.xy, color="#D62728", lw=2.4)
    a.plot(*line.xy, color="k", lw=1.5, ls="--")
    a.annotate("A", line.coords[0], fontsize=13, weight="bold"); a.annotate("B", line.coords[-1], fontsize=13, weight="bold")
    a.set_xlim(vb[0], vb[2]); a.set_ylim(vb[1], vb[3]); a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
    a.set_title(f"A  Groundwater surface (blue contours, m a.s.l.; smoothed {gw.GW_SMOOTH_M:.0f} m) and flow direction\n"
                f"   flows toward {res['groundwater_flow_toward_deg']}°; green = groundwater reaches the surface "
                f"(springs, wet valley floor);\n   light blue = surface flow paths; dashed = cross-section A–B",
                loc="left", fontsize=9.5)
    # --- B cross-section ---
    b = fig.add_axes([0.48, 0.40, 0.50, 0.52])
    top = np.nanmax(zsec) + 2
    bottom = np.nanmin(hsec) - 6
    b.fill_between(dist, bottom, hsec, color="#9ECAE1", alpha=0.7, label="saturated (groundwater)")
    b.fill_between(dist, hsec, zsec, color="#F5F0E1", alpha=1.0, label="unsaturated zone")
    b.fill_between(dist, hsec - 2.1, hsec + 2.1, color="#3182BD", alpha=0.15, label="water-table uncertainty ±2.1 m")
    b.plot(dist, hsec, color="#08519C", lw=2, label="water table (head model)")
    b.plot(dist, zsec, color="#5D4037", lw=1.8, label="ground (LiDAR)")
    for s, L in soils:          # soil columns 0-2.5 m from the soil map
        if not L:
            continue
        zg = float(np.interp(s, dist, zsec))
        for t, top_cm, bot_cm in L:
            cat = dr.CATEGORY.get(t, 3)
            b.add_patch(plt.Rectangle((s - 15, zg - bot_cm / 100), 30, (bot_cm - top_cm) / 100,
                                      color=TEX_COL[cat], ec="#6D4C41", lw=0.3))
    ins = np.array(inside)
    if ins.any():
        b.axvspan(dist[ins].min(), dist[ins].max(), color="#D62728", alpha=0.07)
        xm = dist[ins].mean(); zg = float(np.interp(xm, dist, zsec)); hw = float(np.interp(xm, dist, hsec))
        b.annotate("", xy=(xm, hw + 0.6), xytext=(xm, zg - 2.6),
                   arrowprops=dict(arrowstyle="-|>", color="#3182BD", lw=2.2, ls="--"))
        b.text(xm + 8, (zg + hw) / 2, f"recharge ~{res['recharge_mm_per_year']['mean']} mm/yr\n"
               f"({res['recharge_mm_per_year']['min']}–{res['recharge_mm_per_year']['max']}), "
               f"{res['recharge_Nov_Mar_share_%']} % in Nov–Mar\nslow seep through "
               f"{res['depth_range_under_parcel_m'][0]:.0f}–{res['depth_range_under_parcel_m'][1]:.0f} m",
               fontsize=8.5, color="#08519C", bbox=dict(boxstyle="round", fc="white", alpha=0.85))
        b.text(xm, zg + 0.8, "parcel", ha="center", color="#D62728", fontsize=9, weight="bold")
    # lateral arrows follow the local water-table slope; mark groundwater divides (head maxima)
    for frac in (0.12, 0.35, 0.62, 0.88):
        i = int(frac * (len(dist) - 1)); j = min(i + 30, len(dist) - 1)
        if hsec[j] > hsec[i]:
            i, j = j, i                        # flow from high to low head
        b.annotate("", xy=(dist[j], hsec[j] - 2.5), xytext=(dist[i], hsec[i] - 2.5),
                   arrowprops=dict(arrowstyle="-|>", color="#08306B", lw=1.8))
    k = int(np.nanargmax(hsec))
    if 5 < k < len(dist) - 5:
        b.axvline(dist[k], color="#08306B", ls=":", lw=1)
        b.text(dist[k], hsec[k] + 2.6, "groundwater divide", ha="center", fontsize=8, color="#08306B")
    b.set_xlim(dist[0], dist[-1]); b.set_ylim(bottom, top)
    b.set_xlabel("distance along A → B [m]"); b.set_ylabel("elevation [m a.s.l.] (vertical exaggeration)")
    hand, lab = b.get_legend_handles_labels()
    hand += [Patch(color=TEX_COL[c], label=n) for c, n in ((1, "soil: very light sand"), (2, "soil: loamy sand"),
                                                         (3, "soil: loam / silt / loess"), (4, "soil: heavy"))]
    b.legend(handles=hand, fontsize=7.5, loc="lower left", ncol=2, framealpha=0.9)
    b.set_title("B  Cross-section A–B: soil layers (soil map, 0–2.5 m), unsaturated zone, water table\n"
                f"   Groundwater flows toward ≈{res['groundwater_flow_toward_deg']}° under the parcel, slope "
                f"~{res['head_gradient_m_per_km']} m/km (head smoothed {gw.GW_SMOOTH_M:.0f} m: scale chosen from typical\n"
                "   gradients, not fitted); depth ±2.1 m at wells, larger under ridges; speed unknown "
                "(aquifer permeability not mapped)", loc="left", fontsize=9)
    # --- C recharge by month and year ---
    c1 = fig.add_axes([0.05, 0.06, 0.40, 0.25])
    c1.bar(mon.index, mon.drain, color="#3182BD", label="recharge (drains below roots)")
    c1.plot(mon.index, mon.rain, "k.-", lw=0.8, label="rain")
    c1.plot(mon.index, mon.eta, color="#2CA02C", lw=1.2, label="crop + soil evaporation")
    c1.set_xticks(range(1, 13), list("JFMAMJJASOND")); c1.set_ylabel("mm per month (mean 2005–2025)")
    c1.legend(fontsize=8); c1.set_title("C  When water reaches the subsoil: mostly winter and early spring",
                                        loc="left", fontsize=10)
    c2 = fig.add_axes([0.53, 0.06, 0.44, 0.25])
    c2.bar(yr.index, yr.drain, color="#3182BD", label="recharge")
    c2.plot(yr.index, yr.rain, "k.-", lw=0.8, label="rain")
    c2.set_ylabel("mm per year"); c2.legend(fontsize=8)
    c2.set_title(f"D  Recharge by year: {res['recharge_share_of_rain_%']} % of rain on average "
                 f"({res['crop']} on {'/'.join(t for t, _, _ in res['soil'])})", loc="left", fontsize=10)
    fig.suptitle(f"Water under the surface — parcel {res['parcel_id']}", x=0.03, y=0.995, ha="left", fontsize=13)
    fig.savefig(png, dpi=115)
    print("figure:", png)


if __name__ == "__main__":
    main()
