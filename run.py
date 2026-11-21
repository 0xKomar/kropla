"""Per-parcel soil-water screening for one gmina (FAO-56 bucket), with declared crops.

    uv run --no-sync python run.py                 # gmina Skalbmierz, 2025
    uv run --no-sync python run.py --points 300 --year 2024 --root-cm 100

What this is (see docs/problems.md and VALIDATION.md):
  * a SCREENING model: single-layer FAO-56 water balance (Penman-Monteith ET0, winter-wheat
    Kc curve) per parcel, run only on parcels DECLARED as winter wheat (ARiMR GSA);
  * soil water = SoilGrids texture + Rosetta 3 (same source as SWAP / COBORU / yield_links),
    root zone 0-200 cm by default; SoilGrids wv0033-wv1500 is reported as an uncertainty band;
  * `wheat_index_dt_ha` = KOMPLEKS_FACTOR (assumed) x water response, RESCALED so the
    area-weighted mean equals the GUS regional wheat yield. It is a relative suitability index
    in yield units, NOT an independent yield prediction;
  * validation = does the seasonal water deficit explain year-to-year regional yields
    (quadratic detrending, region stations, calibration year excluded, leave-one-year-out
    skill vs trend-only benchmark).
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import Point, mapping
from shapely.ops import transform as shp_transform

from dzialki import model, soilhydro, sources
from dzialki.stations import STATIONS, nearest

TO_WGS = Transformer.from_crs(2180, 4326, always_xy=True)
BDL_VARS = {"wheat_yield_dt_ha": 4332, "wheat_area_ha": 4331,                # region level
            "ag_land_ares_2002": 9283, "irrigation_abstraction_dam3": 2113,  # gmina
            "agricultural_tax_zl": 76078}                                    # gmina
REGION_STATIONS = {"052610000000": [570, 585]}   # świętokrzyskie: Kielce, Sandomierz (as yield_links)

LIMITATIONS = [
    "wheat_index_dt_ha is an assumed soil-complex factor x FAO-33 water response, rescaled to the "
    "GUS regional mean yield; spatial variation is dominated by the assumed KOMPLEKS_FACTOR.",
    "Single-layer bucket: no runoff, groundwater/capillary rise, drains or SOM dynamics; soil starts "
    "at field capacity on 1 March. Retention scenarios need SWAP (swap_parcel.py).",
    "One weather series (IDW of 3 IMGW stations, ~50 km away) for the whole gmina.",
    "Soil water is a pedotransfer estimate at 250 m (SoilGrids+Rosetta); the SoilGrids wv-based "
    "estimate differs (reported as awc_wv_0_100_mm).",
    "Validation: see 'validation' block (regional GUS yields) and VALIDATION.md (COBORU trials: "
    "SWAP+WOFOST worse than a site-mean baseline).",
]


def regional_weather(lat, lon, year, stations=None):
    """Measured IMGW daily T/rain/sunshine + hourly vapour pressure/wind."""
    from dzialki import swapweather
    st_w = [(s, 1.0) for s in stations] if stations else nearest(lat, lon, 3)
    m = swapweather.weather_for_swap(st_w, [year], lat, measured=True)
    w = pd.DataFrame({"tmax": m.TMAX, "tmin": m.TMIN, "tmean": (m.TMAX + m.TMIN) / 2,
                      "precip": m.RAIN, "rs_mj": m.RAD / 1000, "ea_kpa": m.HUM, "wind": m.WIND,
                      "measured": (m.SRC_HUM == "measured") & (m.SRC_WIND == "measured")})
    return w, [STATIONS[c][0] for c, _ in st_w]


def wheat_price_zl_dt(region_id: str, year: int) -> float | None:
    """GUS average wheat purchase price, zł per dt (BDL var 4859, subject P1458)."""
    return sources.bdl_values(region_id, 4859).get(year)


def sample_parcels(commune_geom, n_points: int, seed: int):
    rng = np.random.default_rng(seed)
    minx, miny, maxx, maxy = commune_geom.bounds
    pts = []
    while len(pts) < n_points:
        p = Point(rng.uniform(minx, maxx), rng.uniform(miny, maxy))
        if commune_geom.contains(p):
            pts.append(p)
    parcels = {}
    for i, p in enumerate(pts, 1):
        res = sources.parcel_at(p.x, p.y)
        if res:
            pid, geom = res
            parcels.setdefault(pid, {"geom": geom, "points": []})["points"].append(p)
        if i % 25 == 0:
            print(f"  ULDK {i}/{n_points} points, {len(parcels)} parcels")
    return pts, parcels


def soil_of_parcel(geom, hit_points):
    probes = [geom.representative_point()] + hit_points[:2]
    found = [s for s in (sources.soil_at(p.x, p.y) for p in probes) if s]
    if not found:
        return None
    k = Counter(s["kompleks"] for s in found).most_common(1)[0][0]
    return next(s for s in found if s["kompleks"] == k)


def loo_rmse(X, y):
    A = np.c_[np.ones(len(y)), X]; err = []
    for i in range(len(y)):
        k = np.arange(len(y)) != i
        b, *_ = np.linalg.lstsq(A[k], y[k], rcond=None); err.append(y[i] - A[i] @ b)
    return float(np.sqrt(np.mean(np.square(err))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--commune", default="260305_3", help="ULDK commune id (TERYT gminy with _type)")
    ap.add_argument("--bdl-unit", default="052615303053", help="GUS BDL gmina unit id")
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--points", type=int, default=150)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--validate-from", type=int, default=2005)
    ap.add_argument("--root-cm", type=int, default=200, choices=[100, 200],
                    help="root-zone depth for plant-available water (calibration on COBORU favoured 200)")
    ap.add_argument("--out", default="data/out")
    ap.add_argument("--et0", choices=["pm", "hargreaves"], default="pm")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    # 1. gmina geometry + sample of parcels -------------------------------
    commune, cname = sources.commune_geometry(a.commune)
    print(f"Gmina {cname or a.commune}: {commune.area/1e4:,.0f} ha")
    pts, parcels = sample_parcels(commune, a.points, a.seed)

    # 2. soil map per parcel ----------------------------------------------
    c_lon, c_lat = TO_WGS.transform(commune.centroid.x, commune.centroid.y)
    rows, arable_hits = [], 0
    for pid, p in parcels.items():
        soil = soil_of_parcel(p["geom"], p["points"]) or {}
        k = soil.get("kompleks")
        arable = k in model.KOMPLEKS_FACTOR
        arable_hits += len(p["points"]) if arable else 0
        rp = p["geom"].representative_point()
        lon, lat = TO_WGS.transform(rp.x, rp.y)
        rows.append({"parcel_id": pid, "area_ha": p["geom"].area / 1e4, "kompleks": k,
                     "kompleks_name": model.KOMPLEKS_NAME.get(k, k), "soil_type": soil.get("typ"),
                     "parent_rock": soil.get("podloze"), "arable": arable, "lon": lon, "lat": lat})
    df = pd.DataFrame(rows)

    # 3. declared crops (ARiMR GSA) ----------------------------------------
    from dzialki.crops import crop_for_parcels
    feats = [{"type": "Feature", "geometry": mapping(shp_transform(TO_WGS.transform, parcels[pid]["geom"])),
              "properties": {"parcel_id": pid}} for pid in df.parcel_id]
    cr = crop_for_parcels(feats, year=a.year)
    df = df.merge(cr[["parcel_id", "crop_code", "crop_en", "share", "source"]].rename(
        columns={"share": "crop_share", "source": "crop_source"}), on="parcel_id", how="left")
    ara = df[df.arable]
    crop_area = ara.groupby(ara.crop_code.fillna("undeclared")).area_ha.sum()
    crop_shares = (crop_area / crop_area.sum()).sort_values(ascending=False).round(3).to_dict()
    is_wheat = df.arable & (df.crop_code == "winter_wheat") & (df.crop_share >= 0.5)

    # 4. soil water: SoilGrids + Rosetta (harmonised with SWAP), wv-based as uncertainty
    prof = soilhydro.profiles_for_points(df.lon, df.lat, pad=0.01)
    df["awc_0_100_mm"] = prof[prof.bot_cm <= 100].groupby("pt").awc_mm.sum(min_count=5).reindex(range(len(df))).values
    df["awc_0_200_mm"] = prof.groupby("pt").awc_mm.sum(min_count=6).reindex(range(len(df))).values
    df["awc_wv_0_100_mm"] = [(sources.soilgrids_awc(lo, la) or {}).get("awc_mm") if w else np.nan
                             for lo, la, w in zip(df.lon, df.lat, is_wheat)]
    awc_col = f"awc_0_{a.root_cm}_mm"

    # 5. weather + bucket on declared winter-wheat parcels ------------------
    weather, st_names = regional_weather(c_lat, c_lon, a.year)
    w = model.season_weather(weather, a.year, c_lat, a.et0)
    print(f"Weather {a.year} ({', '.join(st_names)}): rain {w.precip.sum():.0f} mm, "
          f"ET0 {w.et0.sum():.0f} mm, ETc {w.etc.sum():.0f} mm (1 Mar-20 Jul)")
    ar = df[is_wheat & df[awc_col].notna()].copy()
    ar = ar.join(pd.DataFrame([model.water_balance(w, t) for t in ar[awc_col]], index=ar.index))
    # SoilGrids wv is fetched for 0-100 cm only; 100-200 cm is ASSUMED equal to it (scaled proxy)
    ar["deficit_wv_mm"] = [model.water_balance(w, t)["deficit_mm"] if t == t else np.nan
                           for t in ar.awc_wv_0_100_mm * (a.root_cm / 100)]
    ar["kompleks_factor"] = ar.kompleks.map(model.KOMPLEKS_FACTOR)
    ar["index_raw"] = ar.kompleks_factor * ar.rel_yield_water

    # 6. reconcile with official aggregates (scaling, not validation) -------
    region = sources.bdl_ancestor(a.bdl_unit, 3)
    bdl = {k: sources.bdl_values(region if k.startswith("wheat") else a.bdl_unit, v) for k, v in BDL_VARS.items()}
    y_reg = bdl["wheat_yield_dt_ha"].get(a.year)
    wmean = lambda col, d=ar: float(np.average(d[col], weights=d.area_ha)) if len(d) else np.nan
    k_cal = y_reg / wmean("index_raw") if len(ar) else np.nan
    ar["wheat_index_dt_ha"] = k_cal * ar.index_raw
    price = wheat_price_zl_dt(region, a.year)
    ar["revenue_index_zl_ha"] = ar.wheat_index_dt_ha * price if price else np.nan
    ar["water_use_m3"] = ar.eta_mm * 10 * ar.area_ha
    ar["unmet_demand_m3"] = ar.deficit_mm * 10 * ar.area_ha
    # how much of the index variance is the assumed soil factor alone?
    r2_soil = float(np.corrcoef(ar.kompleks_factor, ar.wheat_index_dt_ha)[0, 1] ** 2) if len(ar) > 2 else np.nan

    arable_share = arable_hits / len(pts)
    arable_ha = arable_share * commune.area / 1e4
    wheat_ha = arable_ha * crop_shares.get("winter_wheat", 0.0)
    last = lambda d: (max(d), d[max(d)]) if d else (None, None)
    summary = {
        "gmina": cname or a.commune, "year": a.year, "weather_stations": st_names,
        "et0_method": w.attrs.get("et0_method"), "root_zone_cm": a.root_cm,
        "measured_humidity_wind_days_pct": round(100 * float(w.measured.mean()), 1),
        "sample": {"points": len(pts), "parcels": len(df), "arable_parcels": int(df.arable.sum()),
                   "declared_winter_wheat_parcels_modelled": len(ar),
                   "arable_share_of_area": round(arable_share, 3)},
        "declared_crop_area_shares_on_arable": crop_shares,
        "season_weather_mm": {"rain": round(w.precip.sum()), "et0": round(w.et0.sum()),
                              "etc_wheat": round(w.etc.sum())},
        "soil_water_mm": {
            f"rosetta_{a.root_cm}cm_mean": round(wmean(awc_col), 1),
            "rosetta_0_100_mean": round(wmean("awc_0_100_mm"), 1),
            "note_deficit_wv": "deficit_wv_mm scales the 0-100 cm SoilGrids wv estimate to the root zone; not an independent 0-200 cm estimate",
            "soilgrids_wv_0_100_mean": round(wmean("awc_wv_0_100_mm"), 1) if ar.awc_wv_0_100_mm.notna().all() else None,
            "r_rosetta_vs_wv_0_100": round(float(ar.awc_0_100_mm.corr(ar.awc_wv_0_100_mm)), 2) if len(ar) > 2 else None},
        "official": {"region_wheat_yield_dt_ha": y_reg, "wheat_price_zl_dt": price,
                     "gmina_ag_land_ha_2002": (bdl["ag_land_ares_2002"].get(2002) or 0) / 100,
                     "gmina_irrigation_abstraction_dam3_latest": last(bdl["irrigation_abstraction_dam3"]),
                     "gmina_agricultural_tax_zl_latest": last(bdl["agricultural_tax_zl"])},
        "index_scaling_factor_dt_ha": round(k_cal, 2) if k_cal == k_cal else None,
        "corr2_assumed_soil_factor_vs_index": round(r2_soil, 3),   # squared correlation, not an additive variance share
        "per_ha_area_weighted_declared_wheat": {
            c: round(wmean(c), 2) for c in ["eta_mm", "etc_mm", "deficit_mm", "deficit_wv_mm",
                                            "wheat_index_dt_ha", "revenue_index_zl_ha"] if len(ar) and ar[c].notna().all()},
    }
    s = summary["per_ha_area_weighted_declared_wheat"]
    if s:
        summary["gmina_declared_wheat_scenario"] = {
            "note": "sample wheat share x arable area; index scaled to the regional GUS mean (not an estimate)",
            "wheat_ha_estimate": round(wheat_ha), "crop_water_use_hm3": round(s["eta_mm"] * 10 * wheat_ha / 1e6, 2),
            "unmet_water_demand_hm3": round(s["deficit_mm"] * 10 * wheat_ha / 1e6, 2),
            "unmet_water_demand_hm3_wv_soil_scaled_0_100_proxy": round(s.get("deficit_wv_mm", np.nan) * 10 * wheat_ha / 1e6, 2)}

    # 7. validation vs regional GUS yields -----------------------------------
    st_reg = REGION_STATIONS.get(region)
    awc_med = float(ar[awc_col].median()) if len(ar) else float(df[awc_col].median())
    val = []
    for yr in range(a.validate_from, a.year + 1):
        if yr not in bdl["wheat_yield_dt_ha"] or yr == a.year:      # exclude the calibration year
            continue
        try:
            wy, _ = regional_weather(c_lat, c_lon, yr, st_reg)
        except Exception as e:
            print(f"  ! weather {yr}: {e}"); continue
        sw = model.season_weather(wy, yr, c_lat, a.et0)
        val.append({"year": yr, "bdl_yield": bdl["wheat_yield_dt_ha"][yr], "et0_mm": float(sw.et0.sum()),
                    **model.water_balance(sw, awc_med)})
    val = pd.DataFrame(val)
    if len(val) > 6:
        t = (val.year - val.year.mean()).to_numpy(float)
        trend = np.c_[t, t ** 2]
        A = np.c_[np.ones(len(t)), trend]
        val["yield_detrended"] = val.bdl_yield - A @ np.linalg.lstsq(A, val.bdl_yield, rcond=None)[0]
        y = val.bdl_yield.to_numpy(float)
        base, withdef = loo_rmse(trend, y), loo_rmse(np.c_[trend, val.deficit_mm], y)
        summary["validation"] = {
            "target": "GUS regional winter+spring wheat yield (dt/ha), quadratic trend removed",
            "weather": f"region stations {[STATIONS[s][0] for s in st_reg] if st_reg else 'gmina IDW'}",
            "years": f"{val.year.min()}-{val.year.max()} (n={len(val)}, calibration year {a.year} excluded)",
            "awc_mm_used": round(awc_med),
            "r_deficit_vs_detrended_yield": round(float(val.deficit_mm.corr(val.yield_detrended)), 2),
            "loo_rmse_trend_only_dt_ha": round(base, 2), "loo_rmse_trend_plus_deficit_dt_ha": round(withdef, 2),
            "loo_skill_vs_trend_%": round(100 * (1 - withdef / base), 1)}
        val.round(3).to_csv(out / "validation_years.csv", index=False)
    summary["limitations"] = LIMITATIONS

    # 8. outputs ---------------------------------------------------------
    full = df.merge(ar[[c for c in ar.columns if c not in df.columns or c == "parcel_id"]],
                    on="parcel_id", how="left")
    full.round(3).to_csv(out / "parcels.csv", index=False)
    fe = []
    for _, r in full.iterrows():
        g = shp_transform(TO_WGS.transform, parcels[r.parcel_id]["geom"])
        props = {k: (None if isinstance(v, float) and math.isnan(v) else
                     (round(v, 3) if isinstance(v, float) else v)) for k, v in r.items()}
        fe.append({"type": "Feature", "geometry": mapping(g), "properties": props})
    (out / "parcels.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": fe},
                                                    ensure_ascii=False, default=str))
    prof.assign(parcel_id=prof.pt.map(df.parcel_id)).round(4).to_csv(out / "soil_hydraulics_layers.csv", index=False)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
    for f in ("correlations_spearman.csv",):
        (out / f).unlink(missing_ok=True)       # mechanical correlations removed (see docs/problems.md 3.1)
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
