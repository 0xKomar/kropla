"""One map per parcel: where water flows and where a pond, a well and a windbreak could go,
with how much each would help in a dry year (from the drought and pond models).

    uv run --no-sync python parcel_plan.py [parcel_id]          # default: vegetables on Skalbmierz loess

Layers: LiDAR hillshade and flow lines, BDOT10k roads/buildings/forest/water, LiDAR pond basins
(1.5 m dam) and the recommended DUG pond sized by pond_supply.py, a well site at the smallest modelled
depth to groundwater inside the parcel (head model on the LiDAR grid; nearby PIG-PIB monitoring wells
listed), and windbreaks: existing shelter from buildings / forest / trees (dzialki/shelter.py), new tree rows
only on edges where they add shelter against the growing-season drying wind, and their effect on the dry-year
shortfall through Penman-Monteith evaporation with the sheltered wind.
Every number on the map says how much it can be trusted.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry import Point, box

from dzialki import groundwater as gw, terrain
import parcel_terrain as pt
import pond_supply as ps
from dzialki import shelter

OUT = Path("data/plan"); OUT.mkdir(parents=True, exist_ok=True)
DEFAULT = "260305_5.0010.417/2"
IRR_DAYS = 90                      # peak irrigation window for the daily well rate
ORDINARY_USE_M3_D = 5.0            # Polish water law: 'zwykłe korzystanie z wód' limit (above -> permit)


WORDS = {"pl": "loose sand", "ps": "sand", "pgl": "loamy sand", "pgm": "loamy sand", "gp": "sandy loam",
         "gl": "loam", "gpl": "loam", "gs": "clay loam", "gc": "clay", "i": "clay", "ip": "clay", "płg": "silt (loess)",
         "pł": "silt (loess)", "płi": "silt (loess)", "org": "organic soil"}


def soil_words(layers_txt: str) -> str:
    parts = []
    for t in (x.split(":")[0] for x in layers_txt.split(";")):
        w = WORDS.get(t, t)
        if w not in parts:
            parts.append(w)
    return " over ".join(parts)


def advice(plan) -> list[str]:
    if plan["dry_year_deficit_mm"] < 5:
        return ["No dry-year water shortfall for this crop on this soil:", "no water measures needed."]
    fix = plan.get("main_fixable_cause")
    if fix == "crop" and plan["crop"] in ("grassland", "temporary_grass", "fodder_legumes"):
        return ["Grassland on this soil runs short every dry summer. Ploughing permanent grassland is",
                "restricted (CAP), so: drought-tolerant mixes (e.g. with tall fescue, cocksfoot, lucerne),",
                "fewer cuts / lower stocking in dry years, and keep it as grassland (protects the sand)."]
    if fix == "crop":
        return [f"Cheapest effective step: a winter crop instead of {plan['crop'].replace('_', ' ')}",
                "(crop water demand is the largest fixable cause)."]
    if fix == "soil":
        return ["Cheapest effective step: build soil water storage (organic matter, cover crops,",
                f"less tillage; ~{plan['gain_som_mm']} mm per +1 % SOM): low storage is the largest fixable cause."]
    return ["Shortfall is mostly weather-driven: store water (pond/well) and irrigate in dry years."]


def pond_result(pid):
    f = Path("data/ponds/pond_supply.json")
    if f.exists():
        for r in json.loads(f.read_text()):
            if r["parcel"]["parcel_id"] == pid:
                return r
    r, _ = ps.evaluate(pid)
    return {**r, "ponds": [{k: v for k, v in p.items() if k != "_daily"} for p in r["ponds"]]}


def groundwater_grid(terr):
    """Depth to groundwater [m] around the parcel from the smoothed water table (500 m)."""
    X, Y, Z, Hs, D = gw.smoothed_water_table(terr["geom"].bounds)
    return X, Y, D


def well_site(terr, X, Y, D, inset=8.0):
    inner = terr["geom"].buffer(-inset)
    best = None
    for x, y, d in zip(X.ravel(), Y.ravel(), D.ravel()):
        if np.isfinite(d) and inner.contains(Point(x, y)) and (best is None or d < best[2]):
            best = (x, y, d)
    return best


def monitoring_wells(geom, n=3, max_km=25):
    u = pd.read_csv("data/groundwater/wells_heads_loo.csv")
    c = geom.centroid
    u["km"] = np.hypot(u.e - c.x, u.n - c.y) / 1000
    u = u[u.km <= max_km].sort_values("km").head(n)
    return [{"place": r.MIEJSCOWOSC, "km": round(r.km, 1), "depth_m": round(r.obs, 1),
             "aquifer_top_m": None if pd.isna(r.GLEBOKOSC_W_OD) else round(r.GLEBOKOSC_W_OD, 1)}
            for r in u.itertuples()]


def obstacle_list(obs, geom, max_m=200.0):
    """Buildings, forests and tree rows near the field: what they are, height, distance, direction."""
    c = geom.centroid
    rows = []
    for o in obs:
        d = o["geom"].distance(geom)
        if d > max_m:
            continue
        oc = o["geom"].centroid
        bearing = (np.degrees(np.arctan2(oc.x - c.x, oc.y - c.y)) + 360) % 360
        rows.append({"what": o["label"], "layer": o["layer"], "height_m": o["height_m"], "distance_m": round(d),
                     "direction_from_field_deg": round(bearing),
                     "shelters_up_to_m": round((10 if o["kind"] == 1 else 15) * o["height_m"])})
    return sorted(rows, key=lambda r: r["distance_m"])


def windbreak_water(pid, terr, SP, pr):
    """Dry-year deficit with open-field wind, today's shelter and the proposed rows (Penman-Monteith)."""
    from dzialki import drought as dr, model
    from drought_causes import weather_series
    par = ps.parcel_inputs(pid, terr)
    w, _ = weather_series(par["lat"], par["lon"], [2004] + ps.YEARS, par["alt"])
    P = pd.DataFrame([{k: par[k] for k in ("layers", "crop_group", "slope", "wtd_m")}])
    out = {}
    for name, W in (("open_field", 0.0), ("today", SP["W_existing"]), ("with_rows", SP["W_with_rows"])):
        w2 = w.copy()
        w2["wind"] = w["wind"] * shelter.wind_factor(W)
        w2["et0"] = model.et0_penman_monteith(w2, par["lat"], alt=par["alt"])
        out[name] = (dr.run_decomposition(P, w2, ps.YEARS)["deficit"][0],
                     float(w2.et0[(w2.index.month >= 4) & (w2.index.month <= 9)].sum() / len(ps.YEARS) / 1))
    d_open = out["open_field"][0]
    dry = np.argsort(-d_open)[:7]
    res = {k: round(float(v[0][dry].mean()), 1) for k, v in out.items()}
    et = {k: v[1] for k, v in out.items()}
    return {"dry_year_deficit_mm": res,
            "saved_by_rows_mm": round(res["today"] - res["with_rows"], 1),
            "et0_Apr_Sep_change_with_rows_%": round(100 * (et["with_rows"] / et["today"] - 1), 1),
            "note": "only the wind term of evaporation changes; warmer, more humid air in the lee and "
                    "competition of tree roots for water at the field edge are not modelled"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parcel", nargs="?", default=DEFAULT)
    a = ap.parse_args()
    pid = a.parcel
    terr = pt.analyze(pid, geom=ps.known_geometry(pid))
    st, geom = terr["stats"], terr["geom"]
    pr = pond_result(pid)
    dro = None
    for f in Path("data/drought").glob("*/parcels.csv"):
        d = pd.read_csv(f)
        if (d.parcel_id == pid).any():
            dro = d[d.parcel_id == pid].iloc[0]
    X, Y, D = groundwater_grid(terr)
    well = well_site(terr, X, Y, D)
    mon = monitoring_wells(geom)
    deficit_m3 = pr["dry_year_deficit_m3"]
    plan = {"parcel_id": pid, "area_ha": round(geom.area / 1e4, 2), "crop": pr["parcel"]["crop_code"],
            "soil": pr["parcel"]["layers"], "dry_year_deficit_mm": pr["dry_year_deficit_mm"],
            "dry_year_deficit_m3": deficit_m3,
            "soil_words": soil_words(pr["parcel"]["layers"]),
            "main_cause": None if dro is None else dro.main_cause,
            "main_fixable_cause": None if dro is None else dro.main_fixable_cause,
            "gain_som_mm": None if dro is None else round(float(dro.gain_soil_organic_matter_mm), 1)}
    # recommended dug pond: smallest size covering >= 50 % (central), else the largest tested
    sz = pr.get("sizing")
    rec_pond = None
    if sz:
        rows = sz["rows"]
        pick = next((r for r in rows if r["covered_%"]["central"] >= 50), rows[-1])
        site = next(p for p in st["pond_candidates"] if p["id"] == sz["site"])
        rec_pond = {"site": sz["site"], "x": site["x"], "y": site["y"], "volume_m3": pick["volume_m3"],
                    "surface_m2": pick["surface_m2"], "covered_%": pick["covered_%"],
                    "distance_to_parcel_m": site["distance_to_parcel_m"], "catchment_ha": sz["catchment_ha"]}
    plan["dug_pond"] = rec_pond
    plan["lidar_pond_sites"] = [{"id": p["id"], "volume_m3": p["volume_m3"], "catchment_ha": p["catchment_ha"],
                                 "covered_%": p["central"]["share_of_dry_year_deficit_covered_%"],
                                 "distance_to_parcel_m": p["distance_to_parcel_m"]} for p in pr["ponds"]]
    if well:
        need_m3_d = deficit_m3 / IRR_DAYS
        inner = [d for x, y, d in zip(X.ravel(), Y.ravel(), D.ravel()) if np.isfinite(d) and geom.contains(Point(x, y))]
        plan["well"] = {"x": round(well[0], 1), "y": round(well[1], 1), "depth_to_water_m": round(float(well[2]), 1),
                        "depth_range_in_parcel_m": [round(float(min(inner)), 1), round(float(max(inner)), 1)],
                        "uncertainty_m": 2.1, "dry_year_need_m3": deficit_m3, "rate_m3_per_day": round(need_m3_d, 1),
                        "permit_needed": need_m3_d > ORDINARY_USE_M3_D, "monitoring_wells": mon}
    # windbreaks: existing shelter from buildings / forest / trees, rows only where they pay off
    obs = shelter.load_obstacles(pid[:4], geom.buffer(500))
    SP = shelter.plan_rows(geom, obs, terr["rose"])
    water = windbreak_water(pid, terr, SP, pr)
    if water["saved_by_rows_mm"] < 3:            # no water benefit -> do not propose rows for drought
        for s in SP["segments"]:
            if s["status"] == "proposed":
                s["status"] = "optional (small extra benefit)"
        SP["new_length_m"], SP["W_with_rows"] = 0.0, SP["W_existing"]
    plan["windbreak"] = {
        "drying_wind_sheltered_now_%": round(100 * SP["W_existing"]),
        "drying_wind_sheltered_with_rows_%": round(100 * SP["W_with_rows"]),
        "new_rows_m": round(SP["new_length_m"]), "row_height_m": shelter.NEW_ROW_H,
        "edges": {s: sum(1 for x in SP["segments"] if x["status"] == s)
                  for s in sorted({x["status"] for x in SP["segments"]})},
        "water": water,
        "basis": "wind reduction curves after Brandle et al. 2004 (porous rows ~50 % at 1-6 H, 0 at 15 H; "
                 "solid/dense ~60 % to 4 H, 0 at 10 H), weighted by Apr-Jul wind power; Penman-Monteith ET0 "
                 "with the sheltered wind; obstacle heights estimated from BDOT10k attributes"}
    plan["buildings_nearby"] = obstacle_list(obs, geom)
    pd.DataFrame(plan["buildings_nearby"]).to_csv(OUT / f"{pid.replace('/', '_')}_obstacles.csv", index=False)
    (OUT / f"{pid.replace('/', '_')}.json").write_text(json.dumps(plan, indent=1, ensure_ascii=False, default=float))
    print(json.dumps(plan, indent=1, ensure_ascii=False, default=float))
    figure(terr, plan, X, Y, D, OUT / f"{pid.replace('/', '_')}.png", SP, obs)


def figure(terr, plan, X, Y, D, png, SP=None, obs=()):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, LogNorm
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch, Rectangle
    from scipy.ndimage import maximum_filter
    g = terr["grid"]; z, x0, ytop, cell = g["z"], g["x0"], g["ytop"], g["cell"]
    ny, nx = z.shape
    ext = [x0, x0 + nx * cell, ytop - ny * cell, ytop]
    geom, vb = terr["geom"], terr["view"].bounds
    fig = plt.figure(figsize=(17, 10))
    ax = fig.add_axes([0.02, 0.05, 0.56, 0.86])
    ax.imshow(terrain.hillshade(z, cell), cmap="gray", extent=ext, vmin=0.2, vmax=1.0)
    ax.imshow(z, cmap="terrain", alpha=0.3, extent=ext)
    cs = ax.contour(np.flipud(z), levels=np.arange(np.floor(np.nanmin(z)), np.nanmax(z), 2.0), extent=ext,
                    colors="k", linewidths=0.3, alpha=0.4, origin="lower")
    ax.clabel(cs, cs.levels[::3], fontsize=6, fmt="%.0f m")
    for f in terr["feats"]:
        colr = {"road": "#444", "rail": "#000", "ditch": "#1f77b4", "stream": "#08519c", "canal": "#08519c",
                "building": "#8B0000", "forest": "#2E7D32", "water": "#1E88E5", "builtup": "#999"}.get(f["kind"], "#666")
        for gg in getattr(f["geom"], "geoms", [f["geom"]]):
            if gg.geom_type == "LineString":
                ax.plot(*gg.xy, color=colr, lw=1.4, ls="--" if f["kind"] == "ditch" else "-")
            elif gg.geom_type == "Polygon":
                ax.fill(*gg.exterior.xy, color=colr, alpha=0.3, lw=0)
    area = g["area_m2"]
    flow = np.ma.masked_less(maximum_filter(area, size=3), 2000)
    ax.imshow(flow, cmap=LinearSegmentedColormap.from_list("f", ["#9ECAE1", "#08306B"]),
              norm=LogNorm(2000, max(area.max(), 1e4)), extent=ext, alpha=0.85)
    # existing obstacles, today's shelter, edge statuses
    if SP is not None:
        Wg = np.ma.masked_less(SP["Wgrid_existing"], 0.03)
        ax.contourf(SP["X"], SP["Y"], Wg, levels=[0.03, 0.1, 0.2, 0.3, 0.6], colors=["#E5F5E0", "#A1D99B", "#41AB5D", "#006D2C"],
                    alpha=0.35)
        for o in obs:
            gg = o["geom"]
            col = {"BUBD_A": "#8B0000", "PTLZ_A": "#1B5E20", "PTUT_A": "#689F38"}.get(o["layer"], "#2E7D32")
            for q in getattr(gg, "geoms", [gg]):
                if q.geom_type == "Polygon":
                    ax.fill(*q.exterior.xy, color=col, alpha=0.75 if o["layer"] == "BUBD_A" else 0.5, lw=0)
        style = {"proposed": ("#1B7F1B", 7, "-"), "already sheltered": ("#00897B", 2.5, "--"),
                 "existing obstacle on this edge": ("#555555", 2.5, ":"),
                 "little drying wind from this side": ("#BDBDBD", 2, ":"),
                 "optional (small extra benefit)": ("#9CCC65", 2, "--")}
        for s in SP["segments"]:
            c, lw, ls = style[s["status"]]
            (ax_, ay_), (bx_, by_) = s["seg"]
            ax.plot([ax_, bx_], [ay_, by_], color=c, lw=lw, ls=ls, solid_capstyle="round", zorder=5)
        prop = [s for s in SP["segments"] if s["status"] == "proposed"]
        if prop:
            mid = np.mean([np.mean(s["seg"], 0) for s in prop], 0)
            wbp = plan["windbreak"]; wt = wbp["water"]
            ax.annotate(f"NEW TREE ROWS {wbp['new_rows_m']} m ({shelter.NEW_ROW_H:.0f} m trees)\n"
                        f"drying wind sheltered: {wbp['drying_wind_sheltered_now_%']} % today → "
                        f"{wbp['drying_wind_sheltered_with_rows_%']} %\n"
                        f"saves ~{wt['saved_by_rows_mm']} mm in a dry year (model, not measured)",
                        tuple(mid), xytext=(-260, -10), textcoords="offset points", fontsize=8, color="#145214",
                        arrowprops=dict(arrowstyle="-", color="#1B7F1B", lw=0.8), zorder=7,
                        bbox=dict(boxstyle="round", fc="white", alpha=0.9))
    # LiDAR pond basins
    sites = {p["id"]: p for p in plan["lidar_pond_sites"]}
    for pid_, poly in terr["basins"]:
        if poly is not None:
            for gg in getattr(poly, "geoms", [poly]):
                ax.fill(*gg.exterior.xy, color="#1E88E5", alpha=0.6, lw=0.5, ec="#0D47A1")
    for p in terr["stats"]["pond_candidates"]:
        s = sites.get(p["id"], {})
        ax.plot(p["x"], p["y"], "o", ms=8, color="#1E88E5", mec="k")
        off = {"P1": (10, -32), "P2": (-150, -40), "P3": (10, -26)}.get(p["id"], (8, -22))
        cov = s.get("covered_%")
        ax.annotate(f"{p['id']}: natural hollow {s.get('volume_m3', 0):.0f} m³\n"
                    + ("no dry-year need" if cov is None else f"covers {cov} % of dry-year need"),
                    (p["x"], p["y"]), xytext=off, textcoords="offset points", fontsize=7,
                    arrowprops=dict(arrowstyle="-", color="#1E88E5", lw=0.6),
                    bbox=dict(boxstyle="round", fc="#E3F2FD", alpha=0.85))
    # recommended dug pond
    dp = plan.get("dug_pond")
    if dp and dp["covered_%"]["central"] >= 10:          # draw only ponds that would actually help
        side = math.sqrt(dp["surface_m2"])
        ax.add_patch(Rectangle((dp["x"] - side / 2, dp["y"] - side / 2), side, side, fc="#0D47A1", ec="white",
                               lw=2, alpha=0.85, zorder=5))
        c = dp["covered_%"]
        ax.annotate(f"POND (dug, 2 m deep) {dp['volume_m3']} m³, {dp['surface_m2']:.0f} m²\n"
                    f"fed by {dp['catchment_ha']} ha of runoff\ncovers ~{c['central']} % ({c['low']}–{c['high']} %) "
                    f"of the dry-year need", (dp["x"], dp["y"]), xytext=(14, 18), textcoords="offset points",
                    fontsize=8.5, weight="bold", color="#0D47A1", zorder=6,
                    bbox=dict(boxstyle="round", fc="white", ec="#0D47A1", alpha=0.92))
    # well
    w = plan.get("well")
    if w:
        ax.plot(w["x"], w["y"], marker="v", ms=15, color="#FF8F00", mec="k", zorder=6)
        ax.annotate(f"WELL: water ~{w['depth_to_water_m']:.0f} m (field {w['depth_range_in_parcel_m'][0]:.0f}–"
                    f"{w['depth_range_in_parcel_m'][1]:.0f} m)\n"
                    f"needs ~{w['rate_m3_per_day']:.0f} m³/day in a dry summer"
                    f"{' → water-law permit' if w['permit_needed'] else ''}",
                    (w["x"], w["y"]), xytext=(-215, 30), textcoords="offset points", fontsize=8, color="#8A4B00",
                    arrowprops=dict(arrowstyle="-", color="#FF8F00", lw=0.8),
                    zorder=6, bbox=dict(boxstyle="round", fc="white", ec="#FF8F00", alpha=0.92))
    for gg in getattr(geom, "geoms", [geom]):
        ax.plot(*gg.exterior.xy, color="#D62728", lw=2.6, zorder=4)
    ax.set_xlim(vb[0], vb[2]); ax.set_ylim(vb[1], vb[3]); ax.set_aspect("equal")
    ax.set_xticks([]); ax.set_yticks([])
    sb = 100
    ax.plot([vb[0] + 20, vb[0] + 20 + sb], [vb[1] + 20] * 2, color="k", lw=3)
    ax.text(vb[0] + 20 + sb / 2, vb[1] + 28, "100 m", ha="center", fontsize=8)
    ax.legend(handles=[Line2D([], [], color="#D62728", lw=2.6, label="parcel"),
                       Patch(color="#08306B", alpha=0.8, label="water flow paths (LiDAR)"),
                       Patch(color="#1E88E5", alpha=0.6, label="natural hollow behind a 1.5 m dam"),
                       Patch(color="#0D47A1", label="recommended dug pond"),
                       Line2D([], [], color="#1B7F1B", lw=6, label="edge: new tree row proposed"),
                       Line2D([], [], color="#00897B", lw=2.5, ls="--", label="edge: already sheltered"),
                       Line2D([], [], color="#555555", lw=2.5, ls=":", label="edge: building / forest on it"),
                       Line2D([], [], color="#9CCC65", lw=2, ls="--", label="edge: optional (small gain)"),
                       Line2D([], [], color="#BDBDBD", lw=2, ls=":", label="edge: little drying wind"),
                       Patch(color="#41AB5D", alpha=0.35, label="shelter today (drying-wind reduction)"),
                       Patch(color="#8B0000", alpha=0.75, label="building"), Patch(color="#1B5E20", alpha=0.5, label="forest / trees"),
                       Line2D([], [], marker="v", color="#FF8F00", ls="", ms=10, mec="k", label="well site")],
              loc="upper left", fontsize=8, framealpha=0.9)
    ax.set_title(f"Parcel {plan['parcel_id']} — {plan['crop'].replace('_', ' ')} on {plan['soil_words']}, {plan['area_ha']} ha: "
                 f"dry-year shortfall {plan['dry_year_deficit_mm']:.0f} mm ≈ {plan['dry_year_deficit_m3']:.0f} m³",
                 loc="left", fontsize=11)
    # wind rose (growing season) - why the windbreak sits on that edge
    rose = terr["rose"]
    ax2 = fig.add_axes([0.62, 0.53, 0.30, 0.37], projection="polar")
    if rose is not None and len(rose):
        th = np.radians(rose.index.to_numpy(float) * 22.5)
        ax2.bar(th, rose.power.to_numpy(float) / rose.power.sum(), width=np.radians(20), color="#1B7F1B", alpha=0.75)
        ax2.set_theta_zero_location("N"); ax2.set_theta_direction(-1); ax2.set_yticklabels([])
        ax2.set_title(f"Drying wind, Apr–Jul ({', '.join(terr['wind_stations'] or [])}):\n"
                      f"share of wind power by direction it comes from", fontsize=9, loc="left")
    # text panel
    ax3 = fig.add_axes([0.61, 0.04, 0.37, 0.42]); ax3.axis("off")
    lines = ["WHAT EACH OPTION WOULD DO IN A DRY YEAR", ""]
    if dp and dp["covered_%"]["central"] < 10:
        lines += [f"Pond: even a dug {dp['volume_m3']} m³ pond covers only ~{dp['covered_%']['central']} % —",
                  "   too little runoff reaches it (rain soaks into this soil); a pond would",
                  "   only work if dug down to shallow groundwater (not mapped here)", ""]
    elif dp:
        lines += [f"Pond (dug {dp['volume_m3']} m³, {dp['distance_to_parcel_m']:.0f} m from the field):",
                  f"   covers ~{dp['covered_%']['central']} % of the shortfall (range {dp['covered_%']['low']}–{dp['covered_%']['high']} %)",
                  "   trust: runoff checked vs a measured loess catchment; pond not validated", ""]
    if plan["dry_year_deficit_mm"] >= 5:
        lines += ["Natural hollows (1.5 m dam): " + ", ".join(f"{s['id']} {s['volume_m3']:.0f} m³ → {s['covered_%']} %"
                                                           for s in plan["lidar_pond_sites"]), "   too small on their own", ""]
    else:
        lines += ["Natural hollows (1.5 m dam): " + ", ".join(f"{s['id']} {s['volume_m3']:.0f} m³" for s in plan["lidar_pond_sites"]),
                  "   could store runoff (erosion control, wildlife) but no irrigation need here", ""]
    if w:
        mw = "; ".join(f"{m['place']} {m['km']} km: {m['depth_m']} m" for m in w["monitoring_wells"])
        lines += [f"Well: water ~{w['depth_to_water_m']:.0f} m below ground at the marked (lowest) spot;",
                  f"   {w['depth_range_in_parcel_m'][0]:.0f}–{w['depth_range_in_parcel_m'][1]:.0f} m across the field "
                  "(smoothed water table; uncertain under ridges)",
                  f"   dry-year need {w['dry_year_need_m3']:.0f} m³ ≈ {w['rate_m3_per_day']:.0f} m³/day over {IRR_DAYS} days",
                  f"   {'> 5 m³/day: needs a water-law permit (check with Wody Polskie)' if w['permit_needed'] else 'within ordinary use'}",
                  f"   nearest monitoring wells: {mw}",
                  "   (those wells lie lower, in valleys, where groundwater is shallow)",
                  "   trust: depth = main aquifer; how much water it yields is unknown", ""]
    if "windbreak" in plan:
        wbp = plan["windbreak"]; wt = wbp["water"]; e = wbp["edges"]
        near = [b for b in plan["buildings_nearby"] if b["layer"] == "BUBD_A"][:4]
        trees = [b for b in plan["buildings_nearby"] if b["layer"] != "BUBD_A"][:2]
        if wbp["new_rows_m"] == 0:
            lines += [f"Windbreaks: field sheltered from {wbp['drying_wind_sheltered_now_%']} % of drying wind today;",
                      "   new rows would not save water here (no dry-year shortfall) - only for erosion / snow", ""]
        else:
            lines += [f"Windbreaks: field sheltered from {wbp['drying_wind_sheltered_now_%']} % of drying wind today "
                      f"(buildings, trees, forest)",
                      f"   new rows {wbp['new_rows_m']} m → {wbp['drying_wind_sheltered_with_rows_%']} %; evaporation "
                      f"{wt['et0_Apr_Sep_change_with_rows_%']} %, dry-year shortfall {wt['dry_year_deficit_mm']['today']:.0f} → "
                      f"{wt['dry_year_deficit_mm']['with_rows']:.0f} mm",
                      f"   not needed on {e.get('already sheltered', 0) + e.get('existing obstacle on this edge', 0)} edge "
                      f"pieces (sheltered / building or forest), {e.get('little drying wind from this side', 0)} with little wind",
                      "   trust: shelter curves from literature, heights estimated; effect not measured", ""]
        items = [f"{b['what'].split(' (')[0]} {b['height_m']:.0f} m, {b['distance_m']} m ({b['direction_from_field_deg']}°)"
                 for b in near + trees]
        lines += ["   nearest obstacles (height, distance, direction):"] + \
                 ["     " + "; ".join(items[i:i + 2]) for i in range(0, len(items), 2)] + [""]
    lines += advice(plan) + ["Positions are screening suggestions; check ownership, permits and soil on site."]
    ax3.text(0, 1, "\n".join(lines), va="top", fontsize=8.6, family="DejaVu Sans")
    fig.savefig(png, dpi=120)
    print("figure:", png)


if __name__ == "__main__":
    main()
