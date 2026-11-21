"""Test the drought water balance against MEASURED soil water (data/poland_obs, docs/poland_obs.md).

    uv run --no-sync python validate_obs.py

IUNG-PIB ADMS probes (digitised charts, 14 located stations, 2020-2025):
  1 dynamics   daily model available water vs measured 10-100 cm storage (z-scores per probe point),
               against two benchmarks that need no soil model: 61-day climatic water balance (SMSR KBW)
               and the 30-day rain sum
  2 stress     model stress days (Ks < 1, Apr-Jul) vs measured days with pF >= 4 in 10-60 cm
  3 soil term  does each station's soil-map profile beat the reference loam for ranking stations by
               stress? (= a direct test of the 'soil' part of the cause split)
Brody PL-Brd (UP Poznań, CC0, ~10 km from Pniewy, 2011-2013):
  4 groundwater  head-model depth vs 3 piezometers; seasonal swing
  5 topsoil      model available water vs measured 10 cm moisture (shallow: a weak test)
Caveats: station positions are village centroids, the crop on each probe point is unknown (winter
cereal assumed, spring cereal / maize as sensitivity), IUNG values are digitised classes.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

from dzialki import drought as dr, groundwater as gw, sources
from drought_causes import weather_series
import gw_heads

OBS = Path("data/poland_obs")
OUT = Path("data/validation"); OUT.mkdir(parents=True, exist_ok=True)
TO_2180 = Transformer.from_crs(4326, 2180, always_xy=True)
CROPS = ["winter_cereal", "spring_cereal", "maize"]


def station_soil(lat, lon, step=400.0, n=2):
    """Majority soil-map profile on arable land in a (2n+1)^2 grid around the village centroid."""
    x0, y0 = TO_2180.transform(lon, lat)
    profs = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            s = sources.soil_at(x0 + i * step, y0 + j * step) or {}
            k = s.get("kompleks") or ""
            if k[:1].isdigit() and not k.endswith("z"):          # arable complexes 1-9
                L = dr.profile_from_soil_map(s.get("textures"), s.get("markers"))
                if L:
                    profs.append(tuple(L))
    if not profs:
        return None, 0, 0.0
    top = Counter(profs).most_common(1)[0]
    return list(top[0]), len(profs), top[1] / len(profs)


def z(x):
    x = pd.Series(x, dtype=float)
    return (x - x.mean()) / x.std()


def corr(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(a[ok], b[ok])[0, 1]) if ok.sum() > 10 else np.nan


def iung():
    st = pd.read_csv(OBS / "iung_stations.csv").dropna(subset=["lat"])
    sto = pd.read_csv(OBS / "iung_adms" / "storage.csv", parse_dates=["date"])
    pairs = pd.read_csv(OBS / "iung_coboru_pairs.csv")
    years = list(range(2020, 2026))
    rows_dyn, rows_stress, meta = [], [], []
    for _, s in st.iterrows():
        layers, n_hits, purity = station_soil(s.lat, s.lon)
        e, n = TO_2180.transform(s.lon, s.lat)
        z_m = float(gw_heads.nmt_heights(np.array([e]), np.array([n]))[0])
        w, stations = weather_series(s.lat, s.lon, [2018, 2019] + years, z_m if np.isfinite(z_m) else 150.0)
        kbw = (w.precip - w.et0).rolling(61).sum()
        rain30 = w.precip.rolling(30).sum()
        meta.append({"station": s.station, "lat": s.lat, "lon": s.lon, "coord": s.coord_confidence,
                     "soil_profile": ";".join(f"{t}:{a}-{b}" for t, a, b in layers) if layers else None,
                     "soil_points": n_hits, "soil_majority_share": round(purity, 2),
                     "smsr_category": dr.CATEGORY.get(layers[0][0]) if layers else None,
                     "weather": ", ".join(stations)})
        print(f"  {s.station}: soil {meta[-1]['soil_profile']} ({n_hits} arable pts, majority {purity:.0%}); "
              f"weather {meta[-1]['weather']}", flush=True)
        if not layers:
            continue
        P = pd.DataFrame([dict(layers=layers, crop_group=c, slope=0.0, wtd_m=np.nan) for c in CROPS]
                         + [dict(layers=dr.REFERENCE_SOIL, crop_group=c, slope=0.0, wtd_m=np.nan) for c in CROPS])
        D = dr.daily_states(P, w)
        aw = pd.DataFrame(D["aw"].T, index=w.index,
                          columns=[f"aw_{c}" for c in CROPS] + [f"awref_{c}" for c in CROPS])
        ks = pd.DataFrame(D["ks"].T, index=w.index,
                          columns=[f"ks_{c}" for c in CROPS] + [f"ksref_{c}" for c in CROPS])
        o = sto[(sto.station == s.station) & sto.date.dt.year.isin(years)]
        for pt, g in o.groupby("point"):
            g = g.set_index("date").sort_index()
            g = g[(g.index.month >= 4) & (g.index.month <= 9)]
            if len(g) < 100:
                continue
            obs = z(g.storage_mid_mm).to_numpy()
            rec = {"station": s.station, "point": pt, "n_days": len(g),
                   "r_kbw61": corr(obs, z(kbw.reindex(g.index)).to_numpy()),
                   "r_rain30": corr(obs, z(rain30.reindex(g.index)).to_numpy())}
            for col in aw.columns:
                rec["r_" + col] = corr(obs, z(aw[col].reindex(g.index)).to_numpy())
            # within-season timing: remove each year's mean from both
            yr = g.index.year
            ob_w = g.storage_mid_mm - g.storage_mid_mm.groupby(yr).transform("mean")
            for col, name in (("aw_winter_cereal", "model"),):
                m = aw[col].reindex(g.index)
                rec[f"r_within_year_{name}"] = corr(ob_w.to_numpy(), (m - m.groupby(yr).transform("mean")).to_numpy())
            k = kbw.reindex(g.index)
            rec["r_within_year_kbw61"] = corr(ob_w.to_numpy(), (k - k.groupby(yr).transform("mean")).to_numpy())
            rows_dyn.append(rec)
        # stress days Apr-Jul per year (model) vs measured pF>=4 days per point-year
        amj = ks[(ks.index.month >= 4) & (ks.index.month <= 7)]
        mstress = (amj < 1).groupby(amj.index.year).sum()
        kb = kbw[(kbw.index.month >= 4) & (kbw.index.month <= 7)].groupby(lambda d: d.year).mean()
        for _, p in pairs[(pairs.station == s.station) & pairs.year.isin(years)].iterrows():
            rows_stress.append({"station": s.station, "point": p.point, "year": p.year,
                                "obs_stress_days_pf4": p.stress_days_pf4, "obs_dry_days_pf3": p.dry_days_pf3,
                                "kbw61_mean_AMJJ": kb.get(p.year),
                                **{f"model_{c}": mstress.loc[p.year, c] for c in mstress.columns}})
    dyn, stress, meta = pd.DataFrame(rows_dyn), pd.DataFrame(rows_stress), pd.DataFrame(meta)
    dyn.round(3).to_csv(OUT / "iung_dynamics.csv", index=False)
    stress.to_csv(OUT / "iung_stress.csv", index=False)
    meta.to_csv(OUT / "iung_station_soil.csv", index=False)

    res = {"stations_used": int(dyn.station.nunique()), "probe_points": len(dyn),
           "1_daily_dynamics_median_r (z-scored, Apr-Sep, per probe point)": {
               c.replace("r_", ""): round(float(dyn[c].median()), 2) for c in dyn.columns if c.startswith("r_")},
           "1_share_of_points_where_model_beats_kbw61_%": round(100 * float((dyn.r_aw_winter_cereal > dyn.r_kbw61).mean())),
           "1_share_of_points_where_model_beats_rain30_%": round(100 * float((dyn.r_aw_winter_cereal > dyn.r_rain30).mean()))}
    # 2 stress days
    S = stress.dropna(subset=["obs_stress_days_pf4"])
    st_mean = S.groupby("station").mean(numeric_only=True)
    anom = S.copy()
    for c in [c for c in S.columns if c.startswith(("model_", "obs_", "kbw"))]:
        anom[c] = S[c] - S.groupby(["station", "point"])[c].transform("mean")
    res["2_stress_days"] = {
        "n_point_years": int(len(S)), "n_stations": int(S.station.nunique()),
        "obs_mean_pf4_days": round(float(S.obs_stress_days_pf4.mean()), 1),
        "model_mean_ks_lt1_days_winter_cereal": round(float(S.model_ks_winter_cereal.mean()), 1),
        "r_all": {c: round(corr(S.obs_stress_days_pf4.to_numpy(), S[c].to_numpy()), 2)
                  for c in S.columns if c.startswith(("model_", "kbw"))},
        "r_year_to_year_within_point": {c: round(corr(anom.obs_stress_days_pf4.to_numpy(), anom[c].to_numpy()), 2)
                                         for c in S.columns if c.startswith(("model_", "kbw"))},
        # 3 between stations: soil-map profile vs reference loam (same weather, same crop)
        "3_r_between_stations": {c: round(corr(st_mean.obs_stress_days_pf4.to_numpy(), st_mean[c].to_numpy()), 2)
                                 for c in st_mean.columns if c.startswith(("model_", "kbw"))}}
    return res


def brody():
    b = pd.read_csv(OBS / "brody_daily.csv", parse_dates=["date"]).set_index("date")
    lat, lon = 52.434, 16.299
    e, n = TO_2180.transform(lon, lat)
    wtd_obs = b[["WTD_1", "WTD_2", "WTD_3"]]
    res = {"period": f"{b.index.min().date()} - {b.index.max().date()}"}
    if wtd_obs.notna().any().any():
        m = wtd_obs.mean(axis=1).dropna()
        unit_scale = 0.01 if m.abs().median() > 20 else 1.0          # cm -> m if needed
        m = m.abs() * unit_scale
        mon = m.groupby(m.index.month).mean()
        res["wtd_observed_m"] = {"mean": round(float(m.mean()), 2), "min": round(float(m.min()), 2),
                                 "max": round(float(m.max()), 2), "seasonal_swing": round(float(mon.max() - mon.min()), 2),
                                 "piezometer_means": [round(float(wtd_obs[c].abs().mean() * unit_scale), 2) for c in wtd_obs]}
        res["wtd_head_model_m"] = round(float(gw.wtd_head_model([e], [n])[0]), 2)
        res["wtd_fan_m"] = round(float(gw.wtd_at([lon], [lat])[0]), 2)
        res["head_model_error_m"] = round(res["wtd_head_model_m"] - res["wtd_observed_m"]["mean"], 2)
    layers, n_hits, purity = station_soil(lat, lon, step=150.0, n=1)
    s0 = sources.soil_at(e, n) or {}
    L0 = dr.profile_from_soil_map(s0.get("textures"), s0.get("markers"))
    layers = L0 or layers
    res["soil_profile"] = ";".join(f"{t}:{a}-{b}" for t, a, b in layers) if layers else None
    if layers:
        z_m = float(gw_heads.nmt_heights(np.array([e]), np.array([n]))[0])
        w, stations = weather_series(lat, lon, [2009, 2010, 2011, 2012, 2013], z_m)
        wt = res.get("wtd_observed_m", {}).get("mean", np.nan)
        P = pd.DataFrame([dict(layers=layers, crop_group="winter_cereal", slope=0.0, wtd_m=np.nan),
                          dict(layers=layers, crop_group="winter_cereal", slope=0.0, wtd_m=wt)])
        D = dr.daily_states(P, w)
        swc = b[["SWC_1", "SWC_2", "SWC_3"]].mean(axis=1)
        sel = swc.index[(swc.index.month >= 4) & (swc.index.month <= 9) & swc.notna()]
        aw = pd.DataFrame(D["aw"].T, index=w.index, columns=["no_gw", "with_obs_gw"]).reindex(sel)
        kbw = (w.precip - w.et0).rolling(61).sum().reindex(sel)
        r30 = w.precip.rolling(30).sum().reindex(sel)
        o = z(swc.reindex(sel)).to_numpy()
        res["topsoil_10cm_r (Apr-Sep, z-scored)"] = {
            "model_no_groundwater": round(corr(o, z(aw.no_gw).to_numpy()), 2),
            "model_with_observed_water_table": round(corr(o, z(aw.with_obs_gw).to_numpy()), 2),
            "kbw61": round(corr(o, z(kbw).to_numpy()), 2), "rain30": round(corr(o, z(r30).to_numpy()), 2)}
        res["weather"] = stations
    return res


def main():
    res = {}
    print("== IUNG ADMS", flush=True)
    res["iung"] = iung()
    print(json.dumps(res["iung"], indent=1, ensure_ascii=False), flush=True)
    print("== Brody", flush=True)
    res["brody"] = brody()
    print(json.dumps(res["brody"], indent=1, ensure_ascii=False), flush=True)
    (OUT / "obs_summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float))


if __name__ == "__main__":
    main()
