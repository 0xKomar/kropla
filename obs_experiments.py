"""Experiments from reports/Improving parcel water models.md, judged on MEASURED soil water (IUNG ADMS).

    uv run --no-sync python obs_experiments.py

Variants of the winter-cereal water balance (dzialki/drought.py), same soil / weather per station:
  base       the PREVIOUS model (Kc 0.7/1.15/0.4, mid-season to 25 Jun, harvest 20 Jul, roots 150 cm from day 1);
             'E3_tail+ini04' is now the default in dzialki/drought.py
  E3_tail    Kc curve ends earlier (senescence from 15 Jun, end 12 Jul = COBORU wax ripeness), Kc mid 1.10, end 0.3
  E3_ini04   Kc ini 0.4 (frozen/dormant early spring, FAO-56 Table 12) instead of 0.7
  E7_roots   roots grow 50 -> 150 cm (two reservoirs: root zone + subsoil)
  E3+E7      both
  root100    max rooting 100 cm (the probe depth), no growth
Benchmarks that need no soil model: 61-day P - ET0 (SMSR KBW) and the 30-day rain sum.
Metrics (pre-set): median over probe points of daily r (z-scored, Apr-Sep); share of points where the
variant beats KBW; within-year r (each year's mean removed); year-to-year r of stress days vs measured
pF >= 4 days within each point; bootstrap 90 % CI of the median r over stations.
"""
from __future__ import annotations

import copy
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from dzialki import drought as dr
import validate_obs as vo
from drought_causes import weather_series

OUT = Path("data/validation")
CACHE = OUT / "iung_inputs.pkl"
BASE = copy.deepcopy(dr.CROPS)
OLD = {"nodes": [(3, 1), (4, 10), (5, 15), (6, 25), (7, 20)], "kc": (0.7, 1.15, 0.4)}
VARIANTS = {
    "base": (OLD, {}),
    "E3_tail": ({"nodes": [(3, 1), (4, 10), (5, 10), (6, 15), (7, 12)], "kc": (0.7, 1.10, 0.3)}, {}),
    "E3_ini04": ({**OLD, "kc": (0.4, 1.15, 0.4)}, {}),
    "E7_roots": (OLD, {"root_growth": True}),
    "E3+E7": ({"nodes": [(3, 1), (4, 10), (5, 10), (6, 15), (7, 12)], "kc": (0.7, 1.10, 0.3)}, {"root_growth": True}),
    "root100": ({**OLD, "root_cm": 100}, {}),
    "E3_tail+ini04": ({"nodes": [(3, 1), (4, 10), (5, 10), (6, 15), (7, 12)], "kc": (0.4, 1.10, 0.3)}, {}),
}


def inputs():
    if CACHE.exists():
        return pickle.loads(CACHE.read_bytes())
    st = pd.read_csv(vo.OBS / "iung_stations.csv").dropna(subset=["lat"])
    sto = pd.read_csv(vo.OBS / "iung_adms" / "storage.csv", parse_dates=["date"])
    pairs = pd.read_csv(vo.OBS / "iung_coboru_pairs.csv")
    meta = pd.read_csv(OUT / "iung_station_soil.csv").set_index("station")
    data = []
    for _, s in st.iterrows():
        prof = meta.loc[s.station, "soil_profile"]
        if not isinstance(prof, str):
            continue
        layers = [(t, int(a), int(b)) for t, ab in (x.split(":") for x in prof.split(";")) for a, b in [ab.split("-")]]
        w, _ = weather_series(s.lat, s.lon, list(range(2018, 2026)), 150.0)
        data.append({"station": s.station, "layers": layers, "weather": w,
                     "obs": sto[(sto.station == s.station) & sto.date.dt.year.between(2020, 2025)],
                     "pairs": pairs[(pairs.station == s.station) & pairs.year.between(2020, 2025)]})
    CACHE.write_bytes(pickle.dumps(data))
    return data


def evaluate(data, crop_patch, scenario):
    dr.CROPS.clear(); dr.CROPS.update(copy.deepcopy(BASE))
    dr.CROPS["winter_cereal"].update(crop_patch)
    pts, stress = [], []
    for d in data:
        w = d["weather"]
        P = pd.DataFrame([dict(layers=d["layers"], crop_group="winter_cereal", slope=0.0, wtd_m=np.nan)])
        S = dr.daily_states(P, w, scenario)
        aw = pd.Series(S["aw"][0], index=w.index)
        ks = pd.Series(S["ks"][0], index=w.index)
        kbw = (w.precip - w.et0).rolling(61).sum()
        r30 = w.precip.rolling(30).sum()
        for pt, g in d["obs"].groupby("point"):
            g = g.set_index("date").sort_index()
            g = g[(g.index.month >= 4) & (g.index.month <= 9)]
            if len(g) < 100:
                continue
            o = vo.z(g.storage_mid_mm).to_numpy()
            yr = g.index.year
            ow = (g.storage_mid_mm - g.storage_mid_mm.groupby(yr).transform("mean")).to_numpy()
            m = aw.reindex(g.index)
            k = kbw.reindex(g.index)
            pts.append({"station": d["station"], "point": pt,
                        "r_model": vo.corr(o, vo.z(m).to_numpy()), "r_kbw": vo.corr(o, vo.z(k).to_numpy()),
                        "r_rain30": vo.corr(o, vo.z(r30.reindex(g.index)).to_numpy()),
                        "rw_model": vo.corr(ow, (m - m.groupby(yr).transform("mean")).to_numpy()),
                        "rw_kbw": vo.corr(ow, (k - k.groupby(yr).transform("mean")).to_numpy())})
        amj = ks[(ks.index.month >= 4) & (ks.index.month <= 7)]
        ms = (amj < 1).groupby(amj.index.year).sum()
        for _, p in d["pairs"].iterrows():
            if np.isfinite(p.stress_days_pf4):
                stress.append({"station": d["station"], "point": p.point, "obs": p.stress_days_pf4,
                               "model": ms.get(p.year, np.nan)})
    dr.CROPS.clear(); dr.CROPS.update(copy.deepcopy(BASE))
    P_, S_ = pd.DataFrame(pts), pd.DataFrame(stress)
    for c in ("obs", "model"):
        S_[c + "_a"] = S_[c] - S_.groupby(["station", "point"])[c].transform("mean")
    # station-block bootstrap of the median daily r
    rng = np.random.default_rng(0)
    stations = P_.station.unique()
    boot = [P_[P_.station.isin(rng.choice(stations, len(stations)))].r_model.median() for _ in range(500)]
    return {"median_r_daily": round(float(P_.r_model.median()), 3),
            "median_r_90ci": [round(float(np.percentile(boot, 5)), 2), round(float(np.percentile(boot, 95)), 2)],
            "median_r_within_year": round(float(P_.rw_model.median()), 3),
            "beats_kbw_%": round(100 * float((P_.r_model > P_.r_kbw).mean())),
            "beats_kbw_within_year_%": round(100 * float((P_.rw_model > P_.rw_kbw).mean())),
            "stress_days_mean_model_vs_obs": [round(float(S_.model.mean()), 1), round(float(S_.obs.mean()), 1)],
            "stress_r_year_to_year": round(vo.corr(S_.obs_a.to_numpy(), S_.model_a.to_numpy()), 2),
            "_bench": {"kbw61": round(float(P_.r_kbw.median()), 3), "rain30": round(float(P_.r_rain30.median()), 3),
                       "kbw61_within_year": round(float(P_.rw_kbw.median()), 3)}}


def main():
    data = inputs()
    res = {name: evaluate(data, patch, sc) for name, (patch, sc) in VARIANTS.items()}
    bench = res["base"]["_bench"]
    for v in res.values():
        v.pop("_bench")
    out = {"benchmarks_median_r": bench, "variants": res,
           "n_stations": len(data), "note": "winter cereal assumed on every probe point (crop unknown)"}
    (OUT / "obs_experiments.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
