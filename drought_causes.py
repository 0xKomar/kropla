"""Per-parcel drought risk, its causes and retention-first measures for one gmina.

    uv run --no-sync python drought_causes.py                        # Pniewy (wielkopolskie, light soils)
    uv run --no-sync python drought_causes.py --commune 260305_3     # Skalbmierz (loess, rolling)

Sequence (KOWR / HackNation brief):
  1 assess   : season water deficit 2005-2025 per parcel (declared 2025 crop), dry-year mean,
               relative yield loss (FAO-33 Ky), IUNG-PIB SMSR soil category, 61-day KBW
  2 causes   : exact Shapley split of the deficit into climate baseline + soil storage +
               surface runoff + groundwater + crop (dzialki/drought.py)
  3 retention: screening effects of soil organic matter, retaining runoff, raising the water
               table (ditch weirs / controlled drainage), shelterbelts
  4 agrotech : winter cereal instead of the declared crop
  5 irrigation: the deficit that is left in dry years after all retention measures
Uncertainty: low/high-water runs (field capacity pF 2.2 vs pF 2.0 x1.15, water table +-2.1 m,
CN +-5) and whether the main cause survives them.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import mapping
from shapely.ops import transform as shp_transform

from dzialki import drought as dr, groundwater as gw, model, sources, swapweather
from dzialki.crops import VOIVODESHIPS, crop_for_parcels
from dzialki.stations import STATIONS, nearest
import gw_heads
import run as runmod

TO_WGS = Transformer.from_crs(2180, 4326, always_xy=True)
CAUSE_PL = {"climate": "weather (rain deficit / evaporative demand)", "soil": "low soil water storage",
            "runoff": "rain lost as surface runoff", "crop": "crop water demand / timing",
            "groundwater": "no groundwater support"}
KNOWN = {"302406_3": "Pniewy", "260305_3": "Skalbmierz"}
WTD_ERR_M = 2.1          # median abs error of the head model (leave-one-well-out)
LOW = {"fc_h": 160, "wtd_shift_m": +WTD_ERR_M, "cn_shift": +5}       # less water than central
HIGH = {"awc_scale": 1.15, "wtd_shift_m": -WTD_ERR_M, "cn_shift": -5}  # more water than central
MEASURES = {   # applied to the parcel's actual state; effect = deficit reduction in dry years
    "soil_organic_matter": ({"taw_add_mm": 10.0},
                            "+1 % SOM in the topsoil ~ +10 mm available water (ITP-PIB rule of thumb; hypothesis)"),
    "retain_runoff": ({"no_runoff": True},
                      "buffer strips / contour tillage / field ponds keep the runoff on the parcel (upper bound)"),
    "raise_water_table_30cm": ({"wtd_shift_m": -0.3},
                               "ditch weirs / controlled drainage raise the water table 10-40 cm "
                               "(Sojka 2019, Kęsicka 2023); only where the parcel is drained"),
    "shelterbelt": ({"et0_scale": 0.95},
                    "mid-field tree belts cut wind and evaporative demand in their lee; -5 % ET0 averaged "
                    "over the field is a conservative hypothesis (Turew studies report ~10-20 % near the "
                    "belt), not validated here; effect scales roughly linearly with the assumed cut"),
}
ALL_RETENTION = {"taw_add_mm": 10.0, "no_runoff": True, "wtd_shift_m": -0.3, "et0_scale": 0.95}


def slope_and_z(e, n, step=25.0):
    """Ground height and slope (m/m) from a 3x3 grid of LiDAR NMT heights around each point."""
    off = np.array([-step, 0, step])
    dx, dy = np.meshgrid(off, off)
    E = (np.asarray(e)[:, None] + dx.ravel()).ravel()
    N = (np.asarray(n)[:, None] + dy.ravel()).ravel()
    z = gw_heads.nmt_heights(E, N).reshape(len(e), 9)
    A = np.c_[np.ones(9), dx.ravel(), dy.ravel()]
    slope, zc = [], []
    for row in z:
        ok = np.isfinite(row)
        if ok.sum() < 5:
            slope.append(np.nan); zc.append(np.nan); continue
        b, *_ = np.linalg.lstsq(A[ok], row[ok], rcond=None)
        slope.append(math.hypot(b[1], b[2])); zc.append(row[4] if np.isfinite(row[4]) else b[0])
    return np.array(slope), np.array(zc)


def weather_series(lat, lon, years, alt, rain="synop"):
    """IMGW synop weather (3 nearest stations). rain="gauges": daily rain from the 4 nearest IMGW rain
    gauges within 25 km (dzialki/raingauges.py; leave-one-out season-rain error 42 mm vs 64 mm from synop),
    falling back to synop where no gauge reports."""
    m = swapweather.weather_for_swap(nearest(lat, lon, 3), list(years), lat, measured=True)
    w = pd.DataFrame({"tmax": m.TMAX, "tmin": m.TMIN, "rs_mj": m.RAD / 1000, "ea_kpa": m.HUM,
                      "wind": m.WIND, "precip": m.RAIN, "filled": m.SRC_MET.eq("filled") if "SRC_MET" in m else False})
    if rain == "gauges":
        from dzialki import raingauges as rg
        D = rg.daily(list(range(2005, 2026)))
        g = rg.idw_rain(D, rg.gauge_positions(rg.names()), lat, lon).reindex(w.index)
        w["precip"] = g.where(g.notna(), w.precip)
    w["et0"] = model.et0_penman_monteith(w, lat, alt=alt)
    return w, [STATIONS[c][0] for c, _ in nearest(lat, lon, 3)]


def region_yield_check(woj: str, years, ref_deficit: pd.Series):
    """Does the gmina's winter-wheat deficit track detrended GUS regional wheat yields?"""
    import yield_links
    name = VOIVODESHIPS.get(woj)
    unit = yield_links.REGIONS.get(name, (None,))[0]
    if unit is None:
        return {"note": f"no region unit for {name}"}
    y = pd.Series(sources.bdl_values(unit, 4332)).reindex(list(years)).dropna()
    d = ref_deficit.reindex(y.index)
    t = (y.index - y.index.values.mean()).to_numpy(float)
    A = np.c_[np.ones(len(t)), t, t ** 2]
    det = y - A @ np.linalg.lstsq(A, y.to_numpy(), rcond=None)[0]
    base = runmod.loo_rmse(np.c_[t, t ** 2], y.to_numpy(float))
    withd = runmod.loo_rmse(np.c_[t, t ** 2, d.to_numpy(float)], y.to_numpy(float))
    return {"target": f"GUS {name} wheat yield (BDL 4332), quadratic trend removed",
            "n_years": int(len(y)), "r_deficit_vs_detrended_yield": round(float(d.corr(det)), 2),
            "loo_skill_vs_trend_%": round(100 * (1 - withd / base), 1),
            "note": "gmina weather vs a whole-voivodeship yield: a consistency check of the deficit "
                    "metric, not a test of the per-parcel cause split"}


def recommend(r) -> list[dict]:
    """Retention-first recommendation chain for one parcel (screening level)."""
    rec = []
    for key, (_, why) in MEASURES.items():
        gain = r[f"gain_{key}_mm"]
        if key == "raise_water_table_30cm" and not (r.wtd_m <= 3.0):
            continue
        if key == "retain_runoff" and r.c_runoff < 3:
            continue
        if gain >= 3:
            rec.append({"step": "retention", "measure": key, "dry_year_gain_mm": round(gain, 1), "basis": why})
    rec.sort(key=lambda x: -x["dry_year_gain_mm"])
    if r.c_crop >= 10:
        rec.append({"step": "agrotechnics", "measure": "winter_cereal_instead_of_" + r.crop_group,
                    "dry_year_gain_mm": round(r.c_crop, 1),
                    "basis": "winter cereals use winter-recharged soil water and are harvested before the "
                             "July-August peak demand (FAO-56 calendars)"})
    if r.residual_after_retention_mm >= 20:
        rec.append({"step": "irrigation (last resort)", "measure": "supplementary irrigation",
                    "dry_year_need_m3_ha": round(r.residual_after_retention_mm * 10),
                    "basis": "deficit left in dry years after all retention measures"})
    return rec


def why_text(r) -> str:
    parts = [f"Dry-year deficit {r.dry_deficit_mm:.0f} mm (range {r.dry_deficit_low_mm:.0f}-"
             f"{r.dry_deficit_high_mm:.0f}) = {100 * r.dry_rel_et_deficit:.0f} % of the crop's water demand "
             f"({r.crop_group.replace('_', ' ')}). This is a water-stress index, not a yield loss: observed "
             f"drought-year losses of Polish winter wheat are ~6-8 % regionally (Oleksiak et al. 2022); the "
             f"FAO-33 single-Ky translation ({100 * r.dry_rel_yield_loss:.0f} %) is a scenario upper bound."]
    parts.append(f"A well-buffered reference parcel would still lack {r.c_climate:.0f} mm (weather).")
    soil_desc = "/".join(f"{t}" for t, _, _ in r.layers)
    terms = {"soil": f"soil {soil_desc} holds {r.taw_mm:.0f} mm in the root zone vs "
                     f"{r.taw_ref_mm:.0f} mm for the reference loam",
             "runoff": f"slope {100 * r.slope:.1f} %, hydrologic group {r.hydro_group}: "
                       f"{r.dry_runoff_mm:.0f} mm of season rain runs off",
             "groundwater": f"water table ~{r.wtd_m:.1f} m (±{WTD_ERR_M} m) supplies "
                            f"{r.dry_cr_mm:.0f} mm by capillary rise",
             "crop": f"{r.crop_group.replace('_', ' ')} vs winter cereal"}
    for f in sorted(dr.FACTORS, key=lambda f: -abs(r[f"c_{f}"])):
        v = r[f"c_{f}"]
        if abs(v) >= 2:
            parts.append(f"{'+' if v > 0 else '−'}{abs(v):.0f} mm {f}: {terms[f]}.")
    parts.append(f"Main cause: {CAUSE_PL[r.main_cause]}"
                 f"{'' if r.main_cause_robust else ' (not robust to input uncertainty)'}.")
    return " ".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--commune", default="302406_3", help="ULDK commune id (default Pniewy)")
    ap.add_argument("--name", default=None, help="gmina name (ULDK often returns none)")
    ap.add_argument("--center", default=None, help="lon,lat: sample a circle instead of the ULDK commune "
                                                   "polygon (when ULDK is down); needs --name")
    ap.add_argument("--radius-km", type=float, default=6.0)
    ap.add_argument("--points", type=int, default=160)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--first", type=int, default=2005)
    ap.add_argument("--last", type=int, default=2025)
    ap.add_argument("--crop-year", type=int, default=2025)
    ap.add_argument("--rain", choices=["synop", "gauges"], default="synop",
                    help="daily rain from synop stations (default) or the dense IMGW rain-gauge network")
    a = ap.parse_args()
    years = list(range(a.first, a.last + 1))

    if a.center:
        lon0, lat0 = map(float, a.center.split(","))
        x0, y0 = Transformer.from_crs(4326, 2180, always_xy=True).transform(lon0, lat0)
        from shapely.geometry import Point
        commune, cname = Point(x0, y0).buffer(1000 * a.radius_km), a.name
    else:
        commune, cname = sources.commune_geometry(a.commune)
    cname = a.name or cname or KNOWN.get(a.commune, a.commune)
    out = Path("data/drought") / ((cname or a.commune).replace(" ", "_") + ("_gauge_rain" if a.rain == "gauges" else "")); out.mkdir(parents=True, exist_ok=True)
    print(f"Gmina {cname}: {commune.area / 1e4:,.0f} ha")
    pts, parcels = runmod.sample_parcels(commune, a.points, a.seed)

    # --- soil map texture + crops -----------------------------------------------------------
    rows = []
    for pid, p in parcels.items():
        rp = p["geom"].representative_point()
        s = sources.soil_at(rp.x, rp.y) or {}
        layers = dr.profile_from_soil_map(s.get("textures"), s.get("markers"))
        lon, lat = TO_WGS.transform(rp.x, rp.y)
        rows.append({"parcel_id": pid, "area_ha": p["geom"].area / 1e4, "n_points": len(p["points"]), "e": rp.x, "n": rp.y, "lon": lon,
                     "lat": lat, "kompleks": s.get("kompleks"), "soil_type": s.get("typ"),
                     "texture_codes": "/".join(t or "-" for t in (s.get("textures") or [])), "layers": layers})
    df = pd.DataFrame(rows)
    feats = [{"type": "Feature", "geometry": mapping(shp_transform(TO_WGS.transform, parcels[pid]["geom"])),
              "properties": {"parcel_id": pid}} for pid in df.parcel_id]
    cr = crop_for_parcels(feats, year=a.crop_year)
    df = df.merge(cr[["parcel_id", "crop_code", "share", "source"]].rename(
        columns={"share": "crop_share", "source": "crop_source"}), on="parcel_id", how="left")
    df["crop_group"] = df.crop_code.map(dr.CROP_GROUP)
    keep = df.crop_group.notna() & df.layers.notna() & (df.crop_share.fillna(0) >= 0.5)
    print(f"{len(df)} parcels sampled; {int(keep.sum())} with a declared field crop and a mapped soil profile")
    d = df[keep].reset_index(drop=True).copy()

    # --- terrain, soil category, water table -------------------------------------------------
    d["slope"], d["z_m"] = slope_and_z(d.e.to_numpy(), d.n.to_numpy())
    d["slope"] = d.slope.fillna(0.0)
    d["top_texture"] = d.layers.map(lambda L: L[0][0])
    d["smsr_category"] = d.top_texture.map(dr.CATEGORY)
    d["hydro_group"] = d.layers.map(dr.hydro_group)
    d["wtd_m"] = gw.wtd_head_model(d.e.to_numpy(), d.n.to_numpy())
    d["taw_ref_mm"] = [dr.taw_mm(dr.REFERENCE_SOIL, dr.CROPS[g]["root_cm"]) for g in d.crop_group]

    # --- weather ---------------------------------------------------------------------------
    c_lon, c_lat = TO_WGS.transform(commune.centroid.x, commune.centroid.y)
    alt = float(np.nanmedian(d.z_m)) if d.z_m.notna().any() else 150.0
    print(f"LiDAR heights found for {int(d.z_m.notna().sum())}/{len(d)} parcels")
    w, st_names = weather_series(c_lat, c_lon, [a.first - 1] + years, alt, rain=a.rain)
    print(f"Weather {a.first - 1}-{a.last}: {', '.join(st_names)}; alt {alt:.0f} m")
    left_out = sorted(set(years) - set(dr.usable_years(w, years)))
    if left_out:
        print(f"seasons left out (gap-filled weather, > 5 interpolated days in IV-IX): {left_out}")
        years = [y for y in years if y not in left_out]

    # --- decompositions: central, low-water, high-water -------------------------------------
    res = {k: dr.run_decomposition(d, w, years, sc) for k, sc in (("c", None), ("lo", LOW), ("hi", HIGH))}
    C = res["c"]
    gm = pd.Series(np.average(C["deficit"], axis=0, weights=d.n_points), index=years)   # point-weighted = area share
    dry = sorted(gm.sort_values(ascending=False).index[:max(3, len(years) // 3)])
    dmask = np.isin(years, dry)
    print("dry years (top third of gmina mean deficit):", dry)

    def dry_mean(x):
        return x[:, dmask].mean(axis=1)
    d["mean_deficit_mm"] = C["deficit"].mean(axis=1)
    d["dry_deficit_mm"] = dry_mean(C["deficit"])
    d["dry_deficit_low_mm"] = dry_mean(res["hi"]["deficit"])
    d["dry_deficit_high_mm"] = dry_mean(res["lo"]["deficit"])
    d["dry_rel_yield_loss"] = dry_mean(C["rel_yield_loss"])          # FAO-33 single-Ky scenario only
    d["dry_rel_et_deficit"] = dry_mean(C["deficit"]) / np.maximum(dry_mean(C["sum_etc"]), 1e-6)
    d["p_loss_gt_20pct"] = (C["rel_yield_loss"] > 0.2).mean(axis=1)
    d["dry_runoff_mm"] = dry_mean(C["sum_runoff"])
    d["dry_cr_mm"] = dry_mean(C["sum_cr"])
    d["taw_mm"] = C["taw"]
    d["c_climate"] = dry_mean(C["baseline"])
    for f in dr.FACTORS:
        d[f"c_{f}"] = dry_mean(C[f])
        for k in ("lo", "hi"):
            d[f"c_{f}_{k}"] = dry_mean(res[k][f])

    def main_cause(sfx=""):
        cols = ["c_climate"] + [f"c_{f}{sfx}" for f in dr.FACTORS]
        base = d["c_climate"] if not sfx else dry_mean(res[sfx.strip("_")]["baseline"])
        m = d[cols].copy(); m["c_climate"] = base
        return m.idxmax(axis=1).str.replace("c_", "").str.replace(sfx, "")
    d["main_cause"] = main_cause()
    d["main_cause_robust"] = (d.main_cause == main_cause("_lo")) & (d.main_cause == main_cause("_hi"))
    # largest structural (fixable on the parcel) cause, if it matters (>= 5 mm per dry season)
    st = d[[f"c_{f}" for f in dr.FACTORS]]
    d["main_fixable_cause"] = st.idxmax(axis=1).str.replace("c_", "").where(st.max(axis=1) >= 5, "none significant")

    # --- measures (screening) ----------------------------------------------------------------
    for key, (sc, _) in MEASURES.items():
        r = dr.run_decomposition(d, w, years, sc)
        d[f"gain_{key}_mm"] = d.dry_deficit_mm - dry_mean(r["deficit"])
    r = dr.run_decomposition(d, w, years, ALL_RETENTION)
    d["residual_after_retention_mm"] = dry_mean(r["deficit"])
    d["why"] = d.apply(why_text, axis=1)
    d["recommendations"] = d.apply(recommend, axis=1)

    # --- consistency checks -------------------------------------------------------------------
    kbw = pd.Series({y: float(dr.kbw_61d(w, y).min()) for y in years})
    wheat_ref = pd.Series(np.median(C["all_runs"][:, 15 ^ 8], axis=0), index=years)   # same parcels, winter cereal
    years_tab = pd.DataFrame({"mean_deficit_mm": gm.round(1), "median_climate_baseline_mm":
                              np.median(C["baseline"], axis=0).round(1), "kbw61_min_mm": kbw.round(0),
                              "season_rain_mm": np.median(C["sum_rain"], axis=0).round(0),
                              "dry_year": [y in dry for y in years]})
    years_tab.index.name = "year"
    woj = str(d.parcel_id.iloc[0])[:2]
    W = lambda col: float(np.average(d[col], weights=d.n_points))
    # random points sample the gmina by AREA, so each point (not each parcel's hectares) is one unit;
    # weighting parcels by their area again would double-count large parcels (review #5)
    share = lambda col: (d.groupby(col).n_points.sum() / d.n_points.sum()).round(3)
    shares = {f: W(f"c_{f}") for f in ["climate"] + dr.FACTORS}
    summary = {
        "gmina": cname, "commune_id": a.commune, "years": f"{a.first}-{a.last}", "dry_years": dry,
        "seasons_left_out_gap_filled_weather": left_out,
        "weather_stations": st_names, "crop_declarations": f"ARiMR GSA {a.crop_year}",
        "sample": {"points": len(pts), "parcels": len(df), "modelled_parcels": len(d),
                   "points_on_modelled_parcels": int(d.n_points.sum()),
                   "points_excluded": {
                       "no_parcel_or_no_declaration (forest, built-up, water, undeclared)":
                           int(len(pts) - df.n_points.sum() + df[df.crop_group.isna()].n_points.sum()),
                       "declared_crop_share_below_0.5": int(df[df.crop_group.notna() & (df.crop_share.fillna(0) < 0.5)].n_points.sum()),
                       "no_soil_map_profile": int(df[df.crop_group.notna() & (df.crop_share.fillna(0) >= 0.5) & df.layers.isna()].n_points.sum())},
                   "weights": "points per parcel (area-proportional sample); shares below are of the modelled "
                              "agricultural area, not of the whole gmina"},
        "crop_groups_area_share": share("crop_group").to_dict(),
        "smsr_soil_category_area_share": share("smsr_category")
        .rename(lambda k: f"{k}: {dr.CATEGORY_NAME[k]}").to_dict(),
        "dry_year_deficit_mm_area_weighted": {"central": round(W("dry_deficit_mm"), 1),
                                              "low": round(W("dry_deficit_low_mm"), 1),
                                              "high": round(W("dry_deficit_high_mm"), 1)},
        "dry_year_cause_split_mm_area_weighted": {k: round(v, 1) for k, v in shares.items()},
        "climate_baseline_mm": {"mean_all_years": round(float(np.median(C["baseline"], axis=0).mean()), 1),
                                "mean_dry_years": round(shares["climate"], 1),
                                "note": "deficit a well-buffered reference parcel (deep medium loam, no runoff, "
                                        "winter cereal) would still have under this weather"},
        "main_cause_area_share": share("main_cause").to_dict(),
        "main_cause_robust_area_share": round(float(d[d.main_cause_robust].n_points.sum() / d.n_points.sum()), 3),
        "main_fixable_cause_area_share": share("main_fixable_cause")
        .round(3).to_dict(),
        "measure_gain_dry_year_mm_area_weighted": {k: round(W(f"gain_{k}_mm"), 1) for k in MEASURES},
        "residual_after_all_retention_mm": round(W("residual_after_retention_mm"), 1),
        "checks": {
            "r_gmina_deficit_vs_kbw61_min (SMSR-style, NOT independent)": round(float(gm.corr(kbw)), 2),
            "regional_yield": region_yield_check(woj, years, wheat_ref)},
        "limitations": dr.LIMITATIONS,
    }

    # --- outputs ---------------------------------------------------------------------------
    flat = d.drop(columns=["recommendations"]).assign(layers=d.layers.map(lambda L: ";".join(f"{t}:{a}-{b}" for t, a, b in L)))
    flat.round(3).to_csv(out / "parcels.csv", index=False)
    years_tab.to_csv(out / "years.csv")
    fe = []
    for _, r in d.iterrows():
        g = shp_transform(TO_WGS.transform, parcels[r.parcel_id]["geom"])
        props = {k: (None if isinstance(v, float) and math.isnan(v) else (round(v, 3) if isinstance(v, float) else v))
                 for k, v in r.items() if k not in ("layers",)}
        props["layers"] = ";".join(f"{t}:{a_}-{b}" for t, a_, b in r.layers)
        fe.append({"type": "Feature", "geometry": mapping(g), "properties": props})
    (out / "parcels.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": fe},
                                                    ensure_ascii=False, default=str))
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    print(years_tab.to_string())
    figure(d, parcels, years_tab, summary, out, commune)


COL = {"climate": "#9D9D9D", "soil": "#B07A3B", "runoff": "#4C78A8", "groundwater": "#54A24B", "crop": "#E45756"}


def figure(d, parcels, years_tab, summary, out, commune=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    fig, ax = plt.subplots(2, 2, figsize=(16, 12))
    a = ax[0, 0]
    for poly in getattr(commune, "geoms", [commune] if commune is not None else []):
        a.plot(*poly.exterior.xy, color="k", lw=0.8)
    for _, r in d.iterrows():
        g = parcels[r.parcel_id]["geom"]
        for poly in getattr(g, "geoms", [g]):
            x, y = poly.exterior.xy
            a.fill(x, y, color=COL[r.main_cause], alpha=0.95 if r.main_cause_robust else 0.45,
                   ec="k", lw=0.3, hatch=None if r.main_cause_robust else "///")
    a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
    a.legend(handles=[Patch(color=COL[k], label=CAUSE_PL[k]) for k in COL if k != "groundwater"]
             + [Patch(fc="w", ec="k", hatch="///", label="cause not robust to input uncertainty")], fontsize=8,
             loc="lower left")
    a.set_title(f"{summary['gmina']}: main cause of dry-year water deficit (sampled parcels)", loc="left")

    a = ax[0, 1]
    s = d.sort_values("dry_deficit_mm", ascending=False).reset_index(drop=True)
    x = np.arange(len(s))
    pos = np.zeros(len(s)); neg = np.zeros(len(s))
    for k in ["climate", "soil", "runoff", "crop", "groundwater"]:
        v = s[f"c_{k}"].to_numpy()
        a.bar(x, np.where(v > 0, v, 0), bottom=pos, color=COL[k], width=1.0, label=CAUSE_PL[k] if k != "groundwater" else "groundwater support (−)")
        a.bar(x, np.where(v < 0, v, 0), bottom=neg, color=COL[k], width=1.0)
        pos += np.where(v > 0, v, 0); neg += np.where(v < 0, v, 0)
    a.plot(x, s.dry_deficit_mm, "k.", ms=3, label="deficit (sum)")
    a.vlines(x, s.dry_deficit_low_mm, s.dry_deficit_high_mm, color="k", lw=0.5, alpha=0.6, label="uncertainty range")
    a.axhline(0, color="k", lw=0.6)
    a.set_xlabel("parcels, sorted by dry-year deficit"); a.set_ylabel("mm per season (mean of dry years)")
    a.legend(fontsize=7); a.set_title("Cause split per parcel (Shapley, sums to the deficit)", loc="left")

    a = ax[1, 0]
    yt = years_tab
    a.bar(yt.index, yt.mean_deficit_mm, color=np.where(yt.dry_year, "#E45756", "#BBBBBB"), label="mean parcel deficit (area-weighted)")
    a.plot(yt.index, yt.median_climate_baseline_mm, "k-o", ms=3, label="climate baseline (reference parcel)")
    a2 = a.twinx(); a2.plot(yt.index, yt.kbw61_min_mm, color="#4C78A8", ls="--", label="lowest 61-day P−ET0 (SMSR-style)")
    a2.set_ylabel("KBW 61 d [mm]", color="#4C78A8"); a2.invert_yaxis()
    a.set_ylabel("deficit [mm]"); a.legend(fontsize=8, loc="upper left"); a2.legend(fontsize=8, loc="upper right")
    a.set_title(f"Years: dry = red; r(deficit, KBW) = "
                f"{summary['checks']['r_gmina_deficit_vs_kbw61_min (SMSR-style, NOT independent)']}", loc="left")

    a = ax[1, 1]
    keys = list(MEASURES) + ["residual"]
    data = [d[f"gain_{k}_mm"] for k in MEASURES] + [d.residual_after_retention_mm]
    a.boxplot(data, orientation="horizontal", tick_labels=[k.replace("_", " ") for k in MEASURES] + ["left for irrigation\n(after all retention)"])
    a.set_xlabel("mm per dry season (per parcel)")
    a.set_title("Retention-first measures: screening effect in dry years (hypotheses, see basis)", loc="left", fontsize=10)
    fig.tight_layout(); fig.savefig(out / "drought_causes.png", dpi=110)
    print("figure:", out / "drought_causes.png")


if __name__ == "__main__":
    main()
