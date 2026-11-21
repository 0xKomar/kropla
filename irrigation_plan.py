"""Lane plan for a hose-reel irrigator on one parcel: where to put the lanes and hydrants, at what
reel speed, how long a pass takes, and how much more evenly the water lands than with the usual
rule of thumb (dzialki/irrigation_layout.py; research in docs/irrigation_placement.md).

    uv run --no-sync python irrigation_plan.py [parcel_id] [--flow 40 --radius 38 --hose 350 --dose 25]

Inputs fetched for the parcel: geometry (earlier runs or ULDK), June-August wind rose of the nearest
IMGW stations (prevailing drying wind, mean speed scaled from 10 m to gun height x0.7), top-soil
texture (soil-agricultural map) -> intake rate vs the gun's application rate, LiDAR NMT heights
-> slope, contour direction, and the pressure change along each run.
Outputs: data/irrigation_plan/<parcel>.json and .png.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from pyproj import Transformer

from dzialki import drought as dr, imgw, irrigation_layout as il, sources
import gw_heads

OUT = Path("data/irrigation_plan"); OUT.mkdir(parents=True, exist_ok=True)
DEFAULT = "260305_5.0010.417/2"
TO_WGS = Transformer.from_crs(2180, 4326, always_xy=True)
PEAK_ETC_MM_D = 4.5           # July crop water use in Poland (design value)
GUN_HEIGHT_FACTOR = 0.70       # log wind profile, z0 = 0.1 m: u(2.5 m) / u(10 m)


def geometry(pid):
    import pond_supply as ps
    g = ps.known_geometry(pid)
    if g is None:
        import parcel_report
        info = parcel_report.parcel_info(pid)
        g = info["geom"] if info else None
    return g


def terrain(geom, step=25.0):
    """Slope (m/m) and the contour direction (deg, math convention) from a plane fit to NMT heights."""
    c = geom.centroid
    off = np.array([-2, -1, 0, 1, 2]) * step
    dx, dy = np.meshgrid(off, off)
    z = gw_heads.nmt_heights(c.x + dx.ravel(), c.y + dy.ravel())
    ok = np.isfinite(z)
    if ok.sum() < 6:
        return None, None
    A = np.c_[np.ones(ok.sum()), dx.ravel()[ok], dy.ravel()[ok]]
    b, *_ = np.linalg.lstsq(A, z[ok], rcond=None)
    slope = math.hypot(b[1], b[2])
    contour = (math.degrees(math.atan2(b[2], b[1])) + 90) % 180
    return slope, contour


def wind(lat, lon):
    rose, mean, names, years = imgw.wind_rose(lat, lon, imgw.recent_full_years(5), months=range(6, 9))
    if rose is None:
        return 2.0, None, [], []
    k = int(rose.power.idxmax())
    from_deg = k * 22.5                                                 # compass, wind FROM
    to_math = (90 - (from_deg + 180)) % 360                             # math angle the wind blows TO
    return mean * GUN_HEIGHT_FACTOR, (from_deg, to_math), names, years


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parcel", nargs="?", default=DEFAULT)
    ap.add_argument("--flow", type=float, default=40.0)
    ap.add_argument("--radius", type=float, default=38.0)
    ap.add_argument("--hose", type=float, default=350.0)
    ap.add_argument("--sector", type=float, default=240.0)
    ap.add_argument("--dose", type=float, default=25.0, help="net dose per pass [mm]")
    a = ap.parse_args()
    geom = geometry(a.parcel)
    if geom is None:
        raise SystemExit(f"no geometry for {a.parcel}")
    c = geom.centroid
    lon, lat = TO_WGS.transform(c.x, c.y)
    m = il.Machine(flow_m3h=a.flow, radius_m=a.radius, hose_m=a.hose, sector_deg=a.sector)
    w_ms, wdir, st, yrs = wind(lat, lon)
    slope, contour = terrain(geom)
    soil = sources.soil_at(c.x, c.y) or {}
    tex = dr.norm_texture((soil.get("textures") or [None])[0])
    r = il.plan(geom, m, a.dose, w_ms, wdir[1] if wdir else 90.0, contour if slope and slope >= 0.02 else None)
    best, naive, sch = r["best"], r["naive"], r["schedule"]
    ends = [p for run in best.runs for p in (run.coords[0], run.coords[-1])]
    z = gw_heads.nmt_heights(np.array([p[0] for p in ends]), np.array([p[1] for p in ends]))
    for i, run in enumerate(sch["runs"]):
        z0, z1 = z[2 * i], z[2 * i + 1]                                # gun start (far end), reel end
        if np.isfinite(z0) and np.isfinite(z1):
            run["gun_start_minus_reel_m"] = round(float(z0 - z1), 1)
            run["gun_pressure_change_bar"] = round(float(-0.098 * (z0 - z1)), 2)
    intake = il.intake_rate(tex, slope if slope is not None else 0.0)
    slope_txt = f"slope {100 * slope:.1f} %" if slope is not None else "slope unknown (LiDAR not reached)"
    rate = sch["avg_rate_mm_h"]
    advice = []
    gain = best.metrics["useful_share_%"] - naive.metrics.get("useful_share_%", 0)
    advice.append(f"Lanes {best.name} ({best.theta_deg:.0f}° from east), {best.spacing_m:.0f} m apart "
                  f"({100 * best.spacing_m / (2 * m.radius_m):.0f} % of the wetted diameter)"
                  + (f", first lane {best.setback_m:.0f} m in from the edge" if best.setback_m else "") + ".")
    advice.append(f"Reel speed ~{sch['speed_mh']} m/h for {a.dose:.0f} mm net; one pass {sch['hours_per_pass']} h "
                  f"({sch['days_per_pass_at_20h']} days at 20 h/day), {sch['m3_per_pass']} m3.")
    advice.append(f"Water landing usefully on the crop: {best.metrics['useful_share_%']} % vs "
                  f"{naive.metrics.get('useful_share_%')} % with the rule-of-thumb layout ({gain:+.1f} points); "
                  f"CU {best.metrics['cu_%']} % vs {naive.metrics.get('cu_%')} %.")
    interval_d = a.dose / PEAK_ETC_MM_D
    if sch["days_per_pass_at_20h"] > interval_d:
        n_need = math.ceil(sch["days_per_pass_at_20h"] / interval_d)
        advice.append(f"One machine cannot keep up: a pass takes {sch['days_per_pass_at_20h']} days but at peak demand "
                      f"({PEAK_ETC_MM_D} mm/day) {a.dose:.0f} mm last only ~{interval_d:.1f} days. Use {n_need} machines, "
                      f"or irrigate only the most sensitive part (~{geom.area / 1e4 * interval_d / sch['days_per_pass_at_20h']:.0f} ha).")
    if intake is not None:
        if rate > intake:
            advice.append(f"Runoff risk: the gun's average rate {rate} mm/h is above the soil's intake "
                          f"~{intake:.0f} mm/h ({tex}, {slope_txt}): use a smaller nozzle / "
                          f"lower pressure, two lighter passes or a boom.")
        else:
            advice.append(f"Application rate {rate} mm/h is below the soil's intake ~{intake:.0f} mm/h ({tex}): no runoff expected.")
    if r["width_across_lanes_m"] < 1.8 * m.radius_m:
        advice.append(f"The field is only ~{r['width_across_lanes_m']} m wide across the lanes, less than the gun's "
                      f"wetted width (~{2 * m.radius_m:.0f} m): one central lane, and the edges still get less "
                      f"({best.metrics['under_80pct_target_share_%']} % of the area under 80 % of the dose). A smaller "
                      "nozzle / part-circle at the edges or a boom (24-40 m) suits strips better.")
    big_dz = [x for x in sch["runs"] if abs(x.get("gun_pressure_change_bar", 0)) >= 0.5]
    if big_dz:
        advice.append(f"{len(big_dz)} run(s) climb or fall >= 5 m: gun pressure changes by >= 0.5 bar along them; "
                      "start the pull from the lower end or adjust the reel speed.")
    advice.append("Irrigate at night or early morning when wind < 2-3 m/s: drift and evaporation losses "
                  "roughly halve (Playán et al. 2005: 15.4 % day vs 8.5 % night, solid sets).")
    res = {"parcel_id": a.parcel, "area_ha": round(geom.area / 1e4, 2), "machine": il.asdict(m),
           "wind": {"design_ms_at_gun": round(w_ms, 1), "prevailing_from_deg": wdir[0] if wdir else None,
                    "stations": st, "years": yrs, "months": "VI-VIII"},
           "soil_top_texture": tex, "slope_%": round(100 * slope, 1) if slope is not None else None,
           "intake_mm_h": intake, "nrcs_spacing_share": r["nrcs_spacing_share"],
           "candidate_directions_deg": {k: round(v) for k, v in r["angles"].items()},
           "layouts_tried": r["layouts_tried"], "best": il.to_dict(best), "rule_of_thumb": il.to_dict(naive),
           "schedule": sch, "advice": advice}
    f = OUT / (a.parcel.replace("/", "_") + ".json")
    f.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    figure(geom, r, res, OUT / (a.parcel.replace("/", "_") + ".png"))
    print("\n".join(advice))
    print(f"-> {f}")


def figure(geom, r, res, png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(13, 6.2))
    x0, y0 = r["origin"]
    ny, nx = r["depth"].shape
    ext = [x0, x0 + nx * il.CELL, y0 - ny * il.CELL, y0]
    vmax = 2 * res["schedule"]["net_target_mm"]
    for ax, D, lay, title in ((axs[0], r["depth_naive"], r["naive"], "Rule of thumb"),
                              (axs[1], r["depth"], r["best"], "Optimised")):
        im = ax.imshow(np.where(D > 0.5, D, np.nan), extent=ext, cmap="YlGnBu", vmin=0, vmax=vmax)
        xs, ys = geom.exterior.xy
        ax.plot(xs, ys, color="#E45756", lw=1.6)
        for run in lay.runs:
            (a0, b0), (a1, b1) = run.coords[0], run.coords[-1]
            ax.annotate("", xy=(a1, b1), xytext=(a0, b0), arrowprops=dict(arrowstyle="->", color="k", lw=1))
            ax.plot(a1, b1, "s", color="k", ms=5)
        mt = lay.metrics
        ax.set_title(f"{title}: {len(lay.runs)} runs, lanes {lay.spacing_m:.0f} m apart\n"
                     f"useful {mt.get('useful_share_%')} %, CU {mt.get('cu_%')} %, off the field {mt.get('off_parcel_share_%')} %",
                     fontsize=9, loc="left")
        ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    fig.colorbar(im, ax=axs, shrink=0.7, label="net depth per pass [mm]  (squares = reel / hydrant, arrows = gun travel)")
    wd = res["wind"]
    fig.suptitle(f"Parcel {res['parcel_id']} ({res['area_ha']} ha): hose-reel lanes for {res['schedule']['net_target_mm']:.0f} mm, "
                 f"wind {wd['design_ms_at_gun']} m/s from {wd['prevailing_from_deg']}°", x=0.01, ha="left", fontsize=10)
    fig.savefig(png, dpi=110, bbox_inches="tight")


if __name__ == "__main__":
    main()
