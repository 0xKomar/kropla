"""Calibrate / test the crop water-use curves of the drought model on GUS regional yields of 9 crops.

    uv run --no-sync python crop_yield_calibration.py

Data (no registration): GUS BDL regional yields 2005-2025 (dt/ha) for winter wheat (all wheat), rye,
triticale, barley, oats, grain maize, potatoes, sugar beet, rapeseed; IMGW synop weather of the stations
inside each region (as yield_links.py); a random sample of ARABLE soil-map profiles per region (1:5000
WMS, within 35 km of the region's stations), so each region carries its real soil mix.
Per crop and region: the season deficit of the drought model (dzialki/drought.py) averaged over the soil
sample, vs detrended yield (quadratic trend), leave-one-year-out skill vs trend only.
Benchmark that needs no soil/crop model: the climatic water balance P - ET0 over the crop's season.
Calendar variants (FAO-56 ranges, Polish phenology) are compared per crop on the median LOO skill.
"""
from __future__ import annotations

import copy
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

from dzialki import drought as dr, model, sources, swapweather
from dzialki.stations import STATIONS
import run as runmod
import yield_links as yl

OUT = Path("data/crop_calibration"); OUT.mkdir(parents=True, exist_ok=True)
YEARS = list(range(2005, 2026))
TO2180 = Transformer.from_crs(4326, 2180, always_xy=True)
# GUS variable -> crop group in the drought model
CROPS = {"wheat": (4332, "winter_cereal"), "rye": (4338, "winter_cereal"), "triticale": (4356, "winter_cereal"),
         "barley": (4344, "spring_cereal"), "oats": (4350, "spring_cereal"), "maize_grain": (47752, "maize"),
         "potatoes": (4368, "potato"), "sugar_beet": (4374, "sugar_beet"), "rapeseed": (4380, "winter_rapeseed")}
# calendar variants per crop group: patches to dr.CROPS[group] (FAO-56 ranges, Polish phenology)
VARIANTS = {
    "winter_cereal": {"default": {},
                      "old_curve": {"nodes": [(3, 1), (4, 10), (5, 15), (6, 25), (7, 20)], "kc": (0.7, 1.15, 0.4)},
                      "iung_curve": {"nodes": [(3, 1), (4, 10), (5, 10), (6, 15), (7, 12)], "kc": (0.4, 1.10, 0.3)}},
    "spring_cereal": {"default": {},
                      "prev_default": {"nodes": [(4, 1), (4, 25), (5, 25), (7, 5), (7, 31)], "kc": (0.3, 1.15, 0.25)},
                      "later_end10Aug": {"nodes": [(4, 10), (5, 5), (6, 5), (7, 15), (8, 10)]}},
    "maize": {"default": {},
              "prev_default": {"nodes": [(5, 1), (5, 31), (7, 5), (8, 25), (9, 30)], "kc": (0.3, 1.2, 0.5)},
              "roots150": {"root_cm": 150}},
    "potato": {"default": {}, "roots80": {"root_cm": 80}, "end20Aug": {"nodes": [(4, 25), (5, 20), (6, 25), (7, 25), (8, 20)]}},
    "sugar_beet": {"default": {}, "prev_default": {"kc": (0.35, 1.2, 0.7), "root_cm": 120}},
    "winter_rapeseed": {"default": {},
                        "ini0.4_end5Jul": {"nodes": [(3, 1), (3, 25), (4, 25), (6, 15), (7, 5)], "kc": (0.4, 1.1, 0.35)}},
}
BASE = copy.deepcopy(dr.CROPS)


def region_soils(stations, n_target=30, radius_km=35, seed=0):
    """Random arable soil-map profiles around the region's stations."""
    rng = np.random.default_rng(seed)
    profs, tries = [], 0
    while len(profs) < n_target and tries < 6 * n_target:
        tries += 1
        s = stations[tries % len(stations)]
        _, lat, lon = STATIONS[s]
        x0, y0 = TO2180.transform(lon, lat)
        r, a = radius_km * 1000 * np.sqrt(rng.random()), 2 * np.pi * rng.random()
        info = sources.soil_at(x0 + r * np.cos(a), y0 + r * np.sin(a)) or {}
        k = info.get("kompleks") or ""
        if k[:1].isdigit() and not k.endswith("z"):
            L = dr.profile_from_soil_map(info.get("textures"), info.get("markers"))
            if L:
                profs.append(L)
    return profs


def region_weather(stations):
    lat = float(np.mean([STATIONS[s][1] for s in stations]))
    m = swapweather.weather_for_swap([(s, 1.0) for s in stations], [2004] + YEARS, lat, measured=True)
    w = pd.DataFrame({"tmax": m.TMAX, "tmin": m.TMIN, "rs_mj": m.RAD / 1000, "ea_kpa": m.HUM,
                      "wind": m.WIND, "precip": m.RAIN})
    w["et0"] = model.et0_penman_monteith(w, lat, alt=120)
    return w


def inputs():
    f = OUT / "inputs.pkl"
    if f.exists():
        return pickle.loads(f.read_bytes())
    data = {}
    for name, (unit, stations) in yl.REGIONS.items():
        print(f"  {name}: soils + weather", flush=True)
        soils = region_soils(stations)
        w = region_weather(stations)
        yields = {c: sources.bdl_values(unit, v) for c, (v, _) in CROPS.items()}
        data[name] = {"soils": soils, "weather": w, "yields": yields}
    f.write_bytes(pickle.dumps(data))
    return data


def season_kbw(w, group):
    c = dr.CROPS[group]
    out = {}
    for y in YEARS:
        s, e = pd.Timestamp(y, *c["nodes"][0]), pd.Timestamp(y, *c["nodes"][-1])
        sel = w.loc[s:e]
        out[y] = float((sel.precip - sel.et0).sum())
    return pd.Series(out)


def skill(x: pd.Series, y: pd.Series):
    d = pd.concat([x.rename("x"), y.rename("y")], axis=1).dropna()
    if len(d) < 10 or d.x.std() == 0:
        return None
    t = (d.index.values - d.index.values.mean()).astype(float)
    trend = np.c_[t, t ** 2]
    A = np.c_[np.ones(len(t)), trend]
    det = d.y - A @ np.linalg.lstsq(A, d.y.to_numpy(float), rcond=None)[0]
    base = runmod.loo_rmse(trend, d.y.to_numpy(float))
    withx = runmod.loo_rmse(np.c_[trend, d.x.to_numpy(float)], d.y.to_numpy(float))
    return {"n": int(len(d)), "r": round(float(d.x.corr(det)), 2), "loo_skill_%": round(100 * (1 - withx / base), 1)}


def evaluate(data, crop, group, patch):
    dr.CROPS.clear(); dr.CROPS.update(copy.deepcopy(BASE)); dr.CROPS[group].update(patch)
    res = {}
    for reg, d in data.items():
        P = pd.DataFrame([dict(layers=L, crop_group=group, slope=0.01, wtd_m=np.nan) for L in d["soils"]])
        D = dr.actual_deficit(P, d["weather"], YEARS)["deficit"].mean(axis=0)
        y = pd.Series(d["yields"][crop]).reindex(YEARS)
        res[reg] = {"model": skill(pd.Series(D, index=YEARS), y),
                    "kbw": skill(season_kbw(d["weather"], group), y),
                    "mean_deficit_mm": round(float(D.mean()), 1)}
    dr.CROPS.clear(); dr.CROPS.update(copy.deepcopy(BASE))
    return res


def summarise(res):
    def med(key, metric):
        v = [r[key][metric] for r in res.values() if r[key] and (r[key]["n"] >= 15)]
        return (round(float(np.median(v)), 2) if v else None), len(v)
    m_r, n = med("model", "r"); m_s, _ = med("model", "loo_skill_%")
    k_r, _ = med("kbw", "r"); k_s, _ = med("kbw", "loo_skill_%")
    return {"regions_n>=15": n, "model_median_r": m_r, "model_median_loo_skill_%": m_s,
            "kbw_median_r": k_r, "kbw_median_loo_skill_%": k_s}


def main():
    data = inputs()
    for reg, d in data.items():
        print(f"  {reg}: {len(d['soils'])} soil profiles; top textures "
              f"{pd.Series([L[0][0] for L in d['soils']]).value_counts().head(3).to_dict()}")
    table, detail = [], {}
    for crop, (var, group) in CROPS.items():
        for vname, patch in VARIANTS[group].items():
            res = evaluate(data, crop, group, patch)
            s = summarise(res)
            table.append({"crop": crop, "group": group, "variant": vname, **s})
            detail[f"{crop}|{vname}"] = res
            print(f"{crop:12s} {vname:18s} model r {s['model_median_r']}, skill {s['model_median_loo_skill_%']} % | "
                  f"P-ET0 r {s['kbw_median_r']}, skill {s['kbw_median_loo_skill_%']} %  (n={s['regions_n>=15']})", flush=True)
    t = pd.DataFrame(table)
    t.to_csv(OUT / "variants.csv", index=False)
    (OUT / "detail.json").write_text(json.dumps(detail, indent=1, ensure_ascii=False))
    figure(t)


def figure(t):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = t[t.variant == "default"].set_index("crop")
    fig, ax = plt.subplots(figsize=(12, 5.5))
    x = np.arange(len(d))
    ax.bar(x - 0.2, d["model_median_loo_skill_%"], 0.4, color="#4C78A8", label="drought model (soil + crop)")
    ax.bar(x + 0.2, d["kbw_median_loo_skill_%"], 0.4, color="#BBBBBB", label="benchmark: season rain − ET0")
    for i, c in enumerate(d.index):
        ax.text(i - 0.2, max(d.loc[c, "model_median_loo_skill_%"], 0) + 0.8, f"r {d.loc[c, 'model_median_r']}",
                ha="center", fontsize=8)
    ax.axhline(0, color="k", lw=0.7)
    ax.set_xticks(x, d.index, rotation=20)
    ax.set_ylabel("median leave-one-year-out skill vs trend [%]")
    ax.set_title("GUS regional yields 2005–2025, 7–8 regions: does the season water deficit explain yield anomalies?",
                 loc="left", fontsize=10)
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(OUT / "crop_skill.png", dpi=120)


if __name__ == "__main__":
    main()
