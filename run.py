"""Per-parcel soil / water / yield / income statistics for one gmina,
reconciled with official aggregates (GUS BDL) for the gmina and region.

    .venv/bin/python run.py                # defaults: gmina Skalbmierz, 2025
    .venv/bin/python run.py --points 300 --year 2024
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

from dzialki import model, sources

TO_WGS = Transformer.from_crs(2180, 4326, always_xy=True)

# IMGW synoptic stations: code -> (name, lat, lon)
STATIONS = {566: ("Kraków-Balice", 50.078, 19.785), 570: ("Kielce-Suków", 50.810, 20.700),
            575: ("Tarnów", 50.030, 20.981), 560: ("Katowice", 50.241, 19.033),
            580: ("Rzeszów-Jasionka", 50.114, 22.042), 595: ("Lesko", 49.467, 22.342),
            500: ("Kłodzko", 50.437, 16.614)}

BDL_VARS = {"wheat_yield_dt_ha": 4332, "wheat_area_ha": 4331,          # region level
            "ag_land_ares_2002": 9283, "irrigation_abstraction_dam3": 2113,  # gmina
            "agricultural_tax_zl": 76078}                                 # gmina


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2)
         * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(a))


def regional_weather(lat, lon, year, n=3):
    """Inverse-distance-weighted daily weather from the n nearest stations."""
    """Measured IMGW daily T/rain/sunshine + hourly vapour pressure/wind (see swapweather)."""
    from dzialki import swapweather
    near = sorted(STATIONS.items(), key=lambda s: haversine_km(lat, lon, s[1][1], s[1][2]))[:n]
    st_w = [(code, 1 / max(haversine_km(lat, lon, slat, slon), 1) ** 2)
            for code, (name, slat, slon) in near]
    m = swapweather.weather_for_swap(st_w, [year], lat, measured=True)
    w = pd.DataFrame({"tmax": m.TMAX, "tmin": m.TMIN, "tmean": (m.TMAX + m.TMIN) / 2,
                      "precip": m.RAIN, "rs_mj": m.RAD / 1000, "ea_kpa": m.HUM, "wind": m.WIND,
                      "measured": (m.SRC_HUM == "measured") & (m.SRC_WIND == "measured")})
    return w, [STATIONS[c][0] for c, _ in near]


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
    parcels, hits = {}, Counter()
    for i, p in enumerate(pts, 1):
        res = sources.parcel_at(p.x, p.y)
        if res:
            pid, geom = res
            parcels.setdefault(pid, {"geom": geom, "points": []})["points"].append(p)
            hits[pid] += 1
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--commune", default="260305_3", help="ULDK commune id (TERYT gminy with _type)")
    ap.add_argument("--bdl-unit", default="052615303053", help="GUS BDL gmina unit id")
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--points", type=int, default=150)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--validate-from", type=int, default=2005)
    ap.add_argument("--out", default="data/out")
    ap.add_argument("--et0", choices=["pm", "hargreaves"], default="pm",
                    help="reference ET: FAO-56 Penman-Monteith (measured humidity/wind) or Hargreaves")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    # 1. gmina geometry + sample of parcels -------------------------------
    commune, cname = sources.commune_geometry(a.commune)
    print(f"Gmina {cname or a.commune}: {commune.area/1e4:,.0f} ha")
    pts, parcels = sample_parcels(commune, a.points, a.seed)

    # 2. soil map + SoilGrids per parcel ---------------------------------
    c_lon, c_lat = TO_WGS.transform(commune.centroid.x, commune.centroid.y)
    rows, arable_hits = [], 0
    for i, (pid, p) in enumerate(parcels.items(), 1):
        soil = soil_of_parcel(p["geom"], p["points"]) or {}
        k = soil.get("kompleks")
        arable = k in model.KOMPLEKS_FACTOR
        arable_hits += len(p["points"]) if arable else 0
        row = {"parcel_id": pid, "area_ha": p["geom"].area / 1e4, "kompleks": k,
               "kompleks_name": model.KOMPLEKS_NAME.get(k, k), "soil_type": soil.get("typ"),
               "parent_rock": soil.get("podloze"), "arable": arable, "geom": p["geom"]}
        if arable:
            rp = p["geom"].representative_point()
            lon, lat = TO_WGS.transform(rp.x, rp.y)
            row.update({"lon": lon, "lat": lat, **(sources.soilgrids_awc(lon, lat) or {})})
        rows.append(row)
        if i % 10 == 0:
            print(f"  soil {i}/{len(parcels)} parcels")
    df = pd.DataFrame(rows)

    # 3. weather + water balance + yield ---------------------------------
    weather, st_names = regional_weather(c_lat, c_lon, a.year)
    w = model.season_weather(weather, a.year, c_lat, a.et0)
    print(f"Weather {a.year} ({', '.join(st_names)}): rain {w.precip.sum():.0f} mm, "
          f"ET0 {w.et0.sum():.0f} mm, ETc {w.etc.sum():.0f} mm (1 Mar-20 Jul)")
    ar = df[df.arable & df.awc_mm.notna()].copy()
    wb = pd.DataFrame([model.water_balance(w, t) for t in ar.awc_mm], index=ar.index)
    ar = ar.join(wb)
    ar["rel_yield_raw"] = ar.kompleks.map(model.KOMPLEKS_FACTOR) * ar.rel_yield_water

    # 4. reconcile with official aggregates ------------------------------
    region = sources.bdl_ancestor(a.bdl_unit, 3)
    bdl = {k: sources.bdl_values(region if k.startswith("wheat") else a.bdl_unit, v)
           for k, v in BDL_VARS.items()}
    y_reg = bdl["wheat_yield_dt_ha"].get(a.year)
    wmean = lambda col, d=ar: float(np.average(d[col], weights=d.area_ha))
    k_cal = y_reg / wmean("rel_yield_raw")
    ar["yield_dt_ha"] = k_cal * ar.rel_yield_raw
    price = wheat_price_zl_dt(region, a.year)
    ar["revenue_zl_ha"] = ar.yield_dt_ha * price if price else np.nan
    ar["revenue_zl"] = ar.revenue_zl_ha * ar.area_ha
    ar["water_use_m3"] = ar.eta_mm * 10 * ar.area_ha        # 1 mm on 1 ha = 10 m3
    ar["irrigation_need_m3"] = ar.deficit_mm * 10 * ar.area_ha
    ar["water_productivity_kg_m3"] = ar.yield_dt_ha * 100 / (ar.eta_mm * 10)

    arable_share = arable_hits / len(pts)
    arable_ha = arable_share * commune.area / 1e4
    last = lambda d: (max(d), d[max(d)]) if d else (None, None)
    summary = {
        "gmina": cname or a.commune, "year": a.year, "weather_stations": st_names,
        "et0_method": w.attrs.get("et0_method"),
        "measured_humidity_wind_days_pct": round(100 * float(w.measured.mean()), 1),
        "sample": {"points": len(pts), "parcels": len(df), "arable_parcels_modelled": len(ar),
                   "arable_share_of_area": round(arable_share, 3)},
        "season_weather_mm": {"rain": round(w.precip.sum()), "et0": round(w.et0.sum()),
                              "etc_wheat": round(w.etc.sum())},
        "official": {"region_wheat_yield_dt_ha": y_reg, "wheat_price_zl_dt": price,
                     "gmina_ag_land_ha_2002": (bdl["ag_land_ares_2002"].get(2002) or 0) / 100,
                     "gmina_irrigation_abstraction_dam3_latest": last(bdl["irrigation_abstraction_dam3"]),
                     "gmina_agricultural_tax_zl_latest": last(bdl["agricultural_tax_zl"])},
        "calibration_factor_dt_ha": round(k_cal, 2),
        "per_ha_area_weighted": {c: round(wmean(c), 2) for c in
                                 ["awc_mm", "etc_mm", "eta_mm", "deficit_mm", "yield_dt_ha",
                                  "revenue_zl_ha", "water_productivity_kg_m3"]
                                 if ar[c].notna().all()},
    }
    s = summary["per_ha_area_weighted"]
    summary["gmina_totals_if_all_arable_in_wheat"] = {
        "arable_ha_estimate": round(arable_ha),
        "crop_water_use_hm3": round(s["eta_mm"] * 10 * arable_ha / 1e6, 2),
        "unmet_water_demand_hm3": round(s["deficit_mm"] * 10 * arable_ha / 1e6, 2),
        "production_t": round(s["yield_dt_ha"] * arable_ha / 10),
        "revenue_mln_zl": round(s.get("revenue_zl_ha", np.nan) * arable_ha / 1e6, 1),
    }

    # 5. correlations ----------------------------------------------------
    ar["kompleks_factor"] = ar.kompleks.map(model.KOMPLEKS_FACTOR)
    cols = ["awc_mm", "kompleks_factor", "clay_pct", "sand_pct", "soc_gkg",
            "eta_mm", "deficit_mm", "stress_days", "yield_dt_ha", "revenue_zl_ha"]
    corr = ar[cols].astype(float).corr(method="spearman").round(2)
    corr.to_csv(out / "correlations_spearman.csv")

    # 6. validation: does the water model explain year-to-year regional yields?
    awc_med = float(ar.awc_mm.median())
    val = []
    for yr in range(a.validate_from, a.year + 1):
        if yr not in bdl["wheat_yield_dt_ha"]:
            continue
        try:
            wy, _ = regional_weather(c_lat, c_lon, yr)
        except Exception as e:
            print(f"  ! weather {yr}: {e}"); continue
        r = model.water_balance(model.season_weather(wy, yr, c_lat, a.et0), awc_med)
        r["et0_mm"] = float(model.season_weather(wy, yr, c_lat, a.et0).et0.sum())
        val.append({"year": yr, "bdl_yield": bdl["wheat_yield_dt_ha"][yr], **r})
    val = pd.DataFrame(val)
    if len(val) > 4:
        trend = np.polyval(np.polyfit(val.year, val.bdl_yield, 1), val.year)
        val["yield_detrended"] = val.bdl_yield - trend
        summary["validation"] = {
            "years": f"{val.year.min()}-{val.year.max()}", "awc_mm_used": round(awc_med),
            "pearson_r_rel_et_vs_detrended_yield": round(val.rel_et.corr(val.yield_detrended), 2),
            "pearson_r_deficit_vs_detrended_yield": round(val.deficit_mm.corr(val.yield_detrended), 2)}
        val.round(3).to_csv(out / "validation_years.csv", index=False)

    # 7. outputs ---------------------------------------------------------
    full = df.drop(columns="geom").merge(
        ar.drop(columns=[c for c in df.columns if c not in ("parcel_id",)]), on="parcel_id", how="left")
    full.round(3).to_csv(out / "parcels.csv", index=False)
    feats = []
    for _, r in full.iterrows():
        g = shp_transform(TO_WGS.transform, parcels[r.parcel_id]["geom"])
        props = {k: (None if isinstance(v, float) and math.isnan(v) else
                     (round(v, 3) if isinstance(v, float) else v)) for k, v in r.items()}
        feats.append({"type": "Feature", "geometry": mapping(g), "properties": props})
    (out / "parcels.geojson").write_text(json.dumps(
        {"type": "FeatureCollection", "features": feats}, ensure_ascii=False, default=str))
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
    print("\nSpearman correlations:\n", corr.to_string())


if __name__ == "__main__":
    main()
