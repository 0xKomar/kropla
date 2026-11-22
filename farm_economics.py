"""Fit crop yield response to water deficit on GUS yields, test it on revenue, and value investments.

    uv run --no-sync python farm_economics.py fit                 # yield response + validation
    uv run --no-sync python farm_economics.py parcels [--gmina Pniewy|Skalbmierz] [--n 12]

fit (needs data/crop_calibration/inputs.pkl from crop_yield_calibration.py):
  per crop, pooled over 7 voivodeships x 2005-2025: relative yield anomaly vs the quadratic trend
  ~ -Ky_emp * (x - regional mean x), x = 1 - ETa/ETc of the calibrated drought model averaged over
  30 arable soil-map profiles per region. Block bootstrap over years -> Ky_emp 10-90 %.
  Validation: leave-one-year-out revenue (yield x GUS price of that year, zł/ha) vs trend-only;
  irrigation: the model with an automatic RAW-trigger irrigation vs Polish field trials.
parcels: for drought_causes.py parcels with a GUS-priced crop, year-by-year margin without and with
  hose-reel irrigation, each retention measure and winter wheat instead of the crop; NPV, payback.
Outputs: data/economics/.
"""
from __future__ import annotations

import argparse
import copy
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from dzialki import drought as dr, economics as ec

OUT = Path("data/economics"); OUT.mkdir(parents=True, exist_ok=True)
CAL = Path("data/crop_calibration/inputs.pkl")
YEARS = list(range(2005, 2026))
# net dose per pass, reel return time, room for rain, stop 3 weeks before harvest / haulm killing,
# no pass on a day with >= 5 mm rain
IRRIGATION = {"dose_mm": 25.0, "min_interval_d": 5, "refill_frac": 0.3, "stop_before_end_d": 21,
              "skip_if_rain_mm": 5.0}
CROP_OF_GUS = {"wheat": "wheat", "rye": "rye", "triticale": "triticale", "barley": "barley", "oats": "oats",
               "maize_grain": "maize_grain", "potatoes": "potatoes", "sugar_beet": "sugar_beet",
               "rapeseed": "rapeseed"}
# Polish field trials (irrigated vs rainfed), for the plausibility check of the irrigation gain
TRIALS = {
    "sugar_beet": [("Bydgoszcz (UTP), light soil, 2005-2020, sprinkler", 22.8,
                    "Kuśmierek-Tomaszewska, Żarski, Dudek, Agronomy 2020 (via doaj.org); +18.1 t/ha"),
                   ("Bydgoszcz, very light soil, 1986-1990", 76.4, "agris.fao.org record 6471ee7e77fd37171a719005")],
    "potatoes": [("Wielkopolska farm, interventional irrigation", 30.0, "agro.icm.edu.pl (Agricultural Engineering)"),
                 ("central Poland, very light soil, drip, 2011-2013", 55.0, "Agronomy 2021, 11(1):33")],
}


# ------------------------------------------------------------------------------------------
def region_panel(data: dict, crop: str, scenario: dict | None = None) -> pd.DataFrame:
    group = ec.CROPS[crop]["group"]
    rows = []
    for reg, d in data.items():
        P = pd.DataFrame([dict(layers=L, crop_group=group, slope=0.01, wtd_m=np.nan) for L in d["soils"]])
        r = dr.actual_deficit(P, d["weather"], YEARS, scenario)
        x = 1 - r["eta"] / np.maximum(r["etc"], 1e-6)              # [soil, year]
        y = pd.Series(d["yields"][crop]).reindex(YEARS)
        ok = set(dr.usable_years(d["weather"], YEARS))
        y[[yr for yr in YEARS if yr not in ok]] = np.nan          # gap-filled weather: no test year
        for i, yr in enumerate(YEARS):
            rows.append(dict(region=reg, year=yr, y=y[yr], x=float(x[:, i].mean()),
                             deficit_mm=float(r["deficit"][:, i].mean()), irr_mm=float(r["irr"][:, i].mean()),
                             x_soils=x[:, i]))
    t = pd.DataFrame(rows)
    return t


def detrend(t: pd.DataFrame, drop_year: int | None = None) -> pd.Series:
    """Quadratic trend per region (fitted without drop_year)."""
    out = pd.Series(np.nan, index=t.index)
    for reg, g in t.groupby("region"):
        g = g.dropna(subset=["y"])
        fit = g[g.year != drop_year] if drop_year else g
        c = np.polyfit(fit.year - 2015, fit.y, 2)
        out[g.index] = np.polyval(c, g.year - 2015)
    return out


def fit_ky(t: pd.DataFrame) -> float:
    a = (t.y - t.trend) / t.trend
    xd = t.x - t.groupby("region").x.transform("mean")
    return float(-np.polyfit(xd, a, 1)[0])


def fit():
    data = pickle.loads(CAL.read_bytes())
    prices = {}
    res, val_rows = {}, []
    rng = np.random.default_rng(0)
    for crop in CROP_OF_GUS:
        t = region_panel(data, crop)
        t = t[t.groupby("region").y.transform("count") >= 15].dropna(subset=["y"]).reset_index(drop=True)
        t["trend"] = detrend(t)
        ky = fit_ky(t)
        boot = []
        for _ in range(400):                                  # resample whole years (all regions together)
            ys = rng.choice(YEARS, len(YEARS))
            b = pd.concat([t[t.year == y] for y in ys], ignore_index=True)
            if b.year.nunique() >= 8:
                boot.append(fit_ky(b))
        a = (t.y - t.trend) / t.trend
        xd = t.x - t.groupby("region").x.transform("mean")
        res[crop] = {"ky": round(ky, 3), "ky_p10": round(float(np.percentile(boot, 10)), 3),
                     "ky_p90": round(float(np.percentile(boot, 90)), 3),
                     "ky_fao33": dr.CROPS[ec.CROPS[crop]["group"]]["ky"],
                     "x_mean": round(float(t.x.mean()), 3), "x_p90": round(float(t.x.quantile(0.9)), 3),
                     "x_mean_by_region": {k: round(float(v), 3) for k, v in t.groupby("region").x.mean().items()},
                     "r": round(float(np.corrcoef(xd, a)[0, 1]), 2), "n": int(len(t)),
                     "regions": int(t.region.nunique()), "anomaly_sd_%": round(100 * float(a.std()), 1)}
        # --- leave-one-year-out revenue test (zł/ha at that year's regional GUS price) ---------
        unit = {name: u for name, (u, _) in __import__("yield_links").REGIONS.items()}
        for reg in t.region.unique():
            prices[(crop, reg)] = ec.price_series(crop, unit[reg])
        err_m, err_t = [], []
        for y in sorted(t.year.unique()):
            tr = t[t.year != y].copy(); tr["trend"] = detrend(t, drop_year=y)[t.year != y]
            k = fit_ky(tr)
            te = t[t.year == y].copy(); te["trend"] = detrend(t, drop_year=y)[t.year == y]
            xm = tr.groupby("region").x.mean()
            pred = te.trend * (1 - k * (te.x - te.region.map(xm)))
            for (_, row), pm in zip(te.iterrows(), pred):
                p = prices[(crop, row.region)].get(int(y))
                if p:
                    err_m.append((pm - row.y) * p); err_t.append((row.trend - row.y) * p)
                    val_rows.append({"crop": crop, "region": row.region, "year": int(y), "price_zl_dt": p,
                                     "revenue_gus_zl_ha": round(row.y * p), "revenue_model_zl_ha": round(pm * p),
                                     "revenue_trend_zl_ha": round(row.trend * p)})
        rm, rt = float(np.sqrt(np.mean(np.square(err_m)))), float(np.sqrt(np.mean(np.square(err_t))))
        res[crop]["loo_revenue_rmse_zl_ha"] = round(rm)
        res[crop]["loo_revenue_rmse_trend_only_zl_ha"] = round(rt)
        res[crop]["loo_revenue_skill_%"] = round(100 * (1 - rm / rt), 1)
        # --- irrigation: simulated gain on the same soils / weather vs Polish trials -------------
        ti = region_panel(data, crop, {"irrigation": IRRIGATION})
        gain = []
        for reg in t.region.unique():
            x0 = t[t.region == reg].set_index("year").x
            x1 = ti[ti.region == reg].set_index("year").x.reindex(x0.index)
            for kk, lab in ((ky, "gus_fit"), (res[crop]["ky_fao33"], "fao33")):
                g = ((1 - kk * x1) / (1 - kk * x0) - 1).mean() * 100
                gain.append({"region": reg, "ky": lab, "gain_%": g})
        gd = pd.DataFrame(gain)
        kp = ti[ti.region == "kujawsko-pomorskie"]
        res[crop]["irrigation"] = {
            "rule": f"irrigate when depletion > RAW, max {IRRIGATION['dose_mm']:.0f} mm net per pass, "
                    f"return >= {IRRIGATION['min_interval_d']} d, stop {100 * IRRIGATION['refill_frac']:.0f} % of RAW "
                    f"below field capacity",
            "net_mm_mean": round(float(ti.irr_mm.mean()), 0),
            "net_mm_p90": round(float(ti.irr_mm.quantile(0.9)), 0),
            "mean_yield_gain_%_gus_fit": round(float(gd[gd.ky == "gus_fit"]["gain_%"].median()), 1),
            "mean_yield_gain_%_fao33": round(float(gd[gd.ky == "fao33"]["gain_%"].median()), 1),
            "kujawsko_pomorskie_net_mm": round(float(kp.irr_mm.mean()), 0) if len(kp) else None,
            "trials": TRIALS.get(crop, []),
        }
        print(f"{crop:12s} Ky {ky:.2f} [{res[crop]['ky_p10']:.2f}-{res[crop]['ky_p90']:.2f}] FAO {res[crop]['ky_fao33']}"
              f" | revenue LOO RMSE {rm:.0f} vs trend {rt:.0f} zł/ha ({res[crop]['loo_revenue_skill_%']} %)"
              f" | irrigation {res[crop]['irrigation']['net_mm_mean']:.0f} mm, +{res[crop]['irrigation']['mean_yield_gain_%_gus_fit']} % "
              f"(FAO {res[crop]['irrigation']['mean_yield_gain_%_fao33']} %)", flush=True)
    ec.RESPONSE_FILE.parent.mkdir(parents=True, exist_ok=True)
    ec.RESPONSE_FILE.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    pd.DataFrame(val_rows).to_csv(OUT / "revenue_loo.csv", index=False)
    fit_figure(res, pd.DataFrame(val_rows))
    return res


def fit_figure(res, v):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    crops = list(res)
    fig, ax = plt.subplots(1, 2, figsize=(13, 5))
    x = np.arange(len(crops))
    k = [res[c]["ky"] for c in crops]
    lo = [res[c]["ky"] - res[c]["ky_p10"] for c in crops]; hi = [res[c]["ky_p90"] - res[c]["ky"] for c in crops]
    ax[0].bar(x, k, 0.5, yerr=[lo, hi], color="#4C78A8", capsize=3, label="fitted on GUS yields (10-90 %)")
    ax[0].scatter(x, [res[c]["ky_fao33"] for c in crops], color="#E45756", zorder=3, label="FAO-33 Ky")
    ax[0].set_xticks(x, crops, rotation=25); ax[0].set_ylabel("yield loss per unit of relative water deficit")
    ax[0].set_title("Yield response to water deficit, 7 voivodeships 2005-2025", loc="left", fontsize=10)
    ax[0].legend(fontsize=8)
    s = [res[c]["loo_revenue_skill_%"] for c in crops]
    ax[1].bar(x, s, 0.5, color=["#54A24B" if v_ > 0 else "#BBBBBB" for v_ in s])
    ax[1].axhline(0, color="k", lw=0.7)
    ax[1].set_xticks(x, crops, rotation=25); ax[1].set_ylabel("RMSE reduction vs trend only [%]")
    ax[1].set_title("Leave-one-year-out revenue (yield x GUS price, zł/ha)", loc="left", fontsize=10)
    fig.tight_layout(); fig.savefig(OUT / "yield_response.png", dpi=120)


# ------------------------------------------------------------------------------------------
def parse_layers(txt: str):
    out = []
    for part in str(txt).split(";"):
        t, rng_ = part.split(":")
        a, b = rng_.split("-")
        out.append((t, int(a), int(b)))
    return out


MEASURE_COSTS = {   # (capex zł/ha, life years, running zł/ha/yr, note) - sources in docs/farm_economics.md
    "soil_organic_matter": (0, 1, 0, "catch crop ~450 zł/ha/yr, offset by the 'międzyplony' eco-scheme "
                                     "(5 pkt x ~92.8 zł = ~464 zł/ha, MRiRW estimate); effect builds over years"),
    "retain_runoff": (0, 1, 100, "contour tillage / grass buffer strips: lost area and extra passes [U]"),
    "raise_water_table_30cm": (1150, 20, 20, "ditch weir ~23 000 zł (Dz.U. 2022 poz. 1316 unit cost) per ~20 ha "
                                             "of drained land; only where the parcel is drained"),
    "shelterbelt": (0, 25, 60, "planting covered by ARiMR 'zadrzewienia' (10 892 zł/ha of belt + "
                               "2 494 zł/ha/yr care premium); cost = margin of the land under the trees, "
                               "~1/15 of the sheltered field"),
}


def parcel_case(row, w, unit, response, years, a=ec.A0, crop=None, ky_key=1, price=None):
    """Per-hectare cases for one parcel: rainfed, irrigated, measures. ky_key: 0 low, 1 central, 2 high.
    case(name, scenario, extra) -> Case; extra(r, y) gives the option's running costs per year."""
    crop = crop or ec.FROM_CODE[row.crop_code]
    c = ec.CROPS[crop]
    ky = ec.ky_range(crop, response)[ky_key]
    P = pd.DataFrame([dict(layers=parse_layers(row.layers), crop_group=c["group"], slope=row.slope,
                           wtd_m=row.wtd_m)])
    typical = ec.trend_yield(crop, unit, years[-1])
    k_level = ec.ky_range(crop, response)[0]
    x_reg = ec.typical_x(crop, response, str(row.parcel_id)[:2])
    ym = typical / max(1 - ky * x_reg, 0.3)              # water-unlimited yield of this variant (reported)
    price = price or ec.price_now(crop, unit, a)["zl_dt"]
    cache = {}

    def run(sc):
        key = json.dumps(sc, sort_keys=True, default=str)
        if key not in cache:
            cache[key] = dr.actual_deficit(P, w, years, sc)
        return cache[key]

    def xs(r):
        return 1 - r["eta"][0] / np.maximum(r["etc"][0], 1e-6)

    def case(name, sc=None, extra=None):
        r = run(sc)
        y = ec.parcel_yields(xs(run(None)), xs(r), typical, x_reg, k_level, ky)
        return ec.Case(name, years, [round(float(v), 1) for v in y],
                       [round(float(v)) for v in ec.margin(y, crop, price, a, typical_yield=typical)],
                       extra_cost_zl=extra(r, y) if extra else [], water_m3=list(np.round(r["irr"][0] * 10 / a.efficiency)))
    return crop, ym, price, case


def irrigation_running(icost, a, price, base_y):
    """Water (energy, fee, tractor hours), labour and the costs of the extra yield (share of its value)."""
    def f(r, y):
        water = r["irr"][0] * 10 / a.efficiency * icost["variable_zl_m3"]
        labour = r["irr_events"][0] * a.labour_h_per_ha_event * a.labour_zl_h
        extra_yield = a.extra_yield_cost_share * np.maximum(np.asarray(y) - np.asarray(base_y), 0) * price
        return list(np.round(water + labour + extra_yield))
    return f


def parcels(gmina: str, n: int):
    from drought_causes import weather_series, MEASURES
    response = ec.load_response()
    d = pd.read_csv(f"data/drought/{gmina}/parcels.csv")
    d = d[d.crop_code.isin(ec.FROM_CODE.keys()) & (d.area_ha >= 0.5)]
    d = d.sort_values("dry_deficit_mm", ascending=False).head(n)
    unit = ec.voivodeship_unit(str(d.parcel_id.iloc[0])[:2])
    lat, lon = d.lat.mean(), d.lon.mean()
    alt = float(np.nanmedian(d.z_m)) if d.z_m.notna().any() else 150.0
    w, st = weather_series(lat, lon, [YEARS[0] - 1] + YEARS, alt)
    years = dr.usable_years(w, YEARS)
    dropped = sorted(set(YEARS) - set(years))
    if dropped:
        print(f"  seasons left out (gap-filled weather): {dropped}")
    a = ec.A0
    farm_ha = ec.irrigation_capacity_ha(a)                     # one machine used to capacity
    icost = ec.irrigation_costs(farm_ha, a)
    a_used = ec.Assumptions(reel_zl=25_000, life_reel_y=8, maintenance_share=0.04)
    icost_used = ec.irrigation_costs(farm_ha, a_used)
    fixed = icost["annuity_zl_ha_year"] + icost["maintenance_zl_ha_year"]
    out = []
    for row in d.itertuples():
        res = {"parcel_id": row.parcel_id, "area_ha": round(row.area_ha, 2), "crop_code": row.crop_code,
               "soil": row.layers, "dry_deficit_mm": round(row.dry_deficit_mm)}
        variants = {}
        pn = ec.price_now(ec.FROM_CODE[row.crop_code], unit, a)
        for kk, lab, pr in ((1, "central", None), (0, "low_response", None), (2, "high_response_fao33", None),
                            (1, "price_p10", pn["low"]), (1, "price_p90", pn["high"])):
            crop, ym, price, case = parcel_case(row, w, unit, response, years, a, ky_key=kk, price=pr)
            base = case("rainfed")
            irr = case("hose-reel irrigation", {"irrigation": IRRIGATION},
                       irrigation_running(icost, a, price, base.yield_dt))
            ev = ec.evaluate_investment(base, irr, icost["capex_zl_ha"], icost["annuity_zl_ha_year"],
                                        icost["maintenance_zl_ha_year"], a)
            ev["water_m3_ha_mean"] = round(float(np.mean(irr.water_m3)))
            ev["water_m3_ha_max"] = round(float(np.max(irr.water_m3)))
            ev["yield_gain_%"] = round(100 * float(np.mean(irr.yield_dt) / max(np.mean(base.yield_dt), 1e-6) - 1), 1)
            dy = float(np.mean(np.array(irr.yield_dt) - np.array(base.yield_dt)))
            run_w = float(np.mean([e - a.extra_yield_cost_share * max(yi - yb, 0) * price
                                   for e, yi, yb in zip(irr.extra_cost_zl, irr.yield_dt, base.yield_dt)]))
            ev["break_even_price_zl_dt"] = (round((fixed + run_w + dy * ec.CROPS[crop]["per_dt_zl"])
                                                  / (dy * (1 - a.extra_yield_cost_share)), 1) if dy > 0 else None)
            variants[lab] = {"irrigation": ev, "base": base}
            if lab == "central":
                res.update({"crop": crop, "price_zl_dt": price, "price": pn, "seasons": years,
                            "typical_yield_dt_ha": round(ec.trend_yield(crop, unit, years[-1]), 1),
                            "potential_yield_dt_ha": round(ym, 1),
                            "rainfed_yield_dt_ha_mean": round(float(np.mean(base.yield_dt)), 1),
                            "rainfed_margin_zl_ha_mean": round(float(np.mean(base.margin_zl))),
                            "rainfed_margin_zl_ha_worst": round(float(np.min(base.margin_zl))),
                            "rainfed_by_year": [{"year": y, "yield_dt_ha": yy, "margin_zl_ha": m}
                                                for y, yy, m in zip(base.years, base.yield_dt, base.margin_zl)]})
                res["irrigation"] = ev
                evu = ec.evaluate_investment(base, irr, icost_used["capex_zl_ha"], icost_used["annuity_zl_ha_year"],
                                             icost_used["maintenance_zl_ha_year"], a)
                res["irrigation_used_reel"] = {k: evu[k] for k in ("capex_zl_ha", "mean_net_gain_zl_ha", "npv_zl_ha",
                                                                   "payback_years", "years_paying_off", "n_years")}
                meas = {}
                for key, (sc, _) in MEASURES.items():
                    cap, life, run_, note = MEASURE_COSTS[key]
                    if key == "raise_water_table_30cm" and not (row.wtd_m <= 3.0):
                        continue
                    if key == "shelterbelt":
                        run_ = run_ + float(np.mean(base.margin_zl)) / 15 if np.mean(base.margin_zl) > 0 else run_
                    m = case(key, sc, lambda r, y, run_=run_: [run_] * len(years))
                    meas[key] = ec.evaluate_investment(base, m, cap, ec.annuity(cap, a.discount_rate, life) if cap else 0, 0, a)
                    meas[key]["cost_basis"] = note
                res["retention"] = meas
                if crop not in ("wheat", "rye", "triticale"):
                    _, ymw, pw, casew = parcel_case(row, w, unit, response, years, a, crop="wheat")
                    ww = casew("winter wheat instead")
                    sw = ec.evaluate_investment(base, ww, 0, 0, 0, a)
                    sw["note"] = "difference of gross margins (revenue - direct costs) at prudent prices"
                    res["crop_change_to_winter_wheat"] = sw
        res["irrigation_range"] = {lab: {k: v["irrigation"][k] for k in ("mean_net_gain_zl_ha", "npv_zl_ha",
                                                                          "payback_years", "years_paying_off")}
                                   for lab, v in variants.items()}
        out.append(res)
        rg = res["irrigation_range"]
        print(f"{row.parcel_id:24s} {res['crop']:11s} {row.layers:18s} {res['rainfed_yield_dt_ha_mean']:6.1f} dt "
              f"rainfed {res['rainfed_margin_zl_ha_mean']:6d} zł/ha | irr +{ev_c(res)['yield_gain_%']} %, "
              f"{ev_c(res)['water_m3_ha_mean']} m3/ha, net {ev_c(res)['mean_net_gain_zl_ha']:6d} zł/ha/yr, "
              f"NPV {ev_c(res)['npv_zl_ha']:7d} [resp {rg['low_response']['npv_zl_ha']}..{rg['high_response_fao33']['npv_zl_ha']}; "
              f"price {rg['price_p10']['npv_zl_ha']}..{rg['price_p90']['npv_zl_ha']}]; break-even "
              f"{ev_c(res)['break_even_price_zl_dt']} vs {res['price_zl_dt']} zł/dt", flush=True)
    summary = {"gmina": gmina, "weather_stations": st, "voivodeship_unit": unit, "seasons": years,
               "seasons_left_out_gap_filled_weather": dropped,
               "irrigation_set_used_reel": icost_used,
               "irrigation_set": {**icost, "farm_irrigated_ha": round(farm_ha, 1),
                                  "rule": IRRIGATION, "assumptions": ec.asdict(a)},
               "parcels": out}
    f = OUT / f"parcels_{gmina}.json"
    f.write_text(json.dumps(summary, indent=1, ensure_ascii=False,
                            default=lambda o: ec.asdict(o) if hasattr(o, "__dataclass_fields__") else str(o)))
    parcel_figure(out, gmina)
    print(f"-> {f}")


def ev_c(res):
    return res["irrigation"]


def parcel_figure(out, gmina):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(12, 0.45 * len(out) + 1.8))
    names = [f"{r['parcel_id'].split('_')[-1]} {r['crop']} ({r['soil'].split(':')[0]})" for r in out]
    y = np.arange(len(out))
    opts = [("irrigation", "#4C78A8", lambda r: r["irrigation"]["mean_net_gain_zl_ha"])]
    for key, col in (("soil_organic_matter", "#54A24B"), ("retain_runoff", "#EECA3B"),
                     ("raise_water_table_30cm", "#72B7B2"), ("shelterbelt", "#9D755D")):
        opts.append((key, col, lambda r, key=key: r["retention"].get(key, {}).get("mean_net_gain_zl_ha", np.nan)))
    opts.append(("winter wheat instead", "#B279A2",
                 lambda r: r.get("crop_change_to_winter_wheat", {}).get("mean_net_gain_zl_ha", np.nan)))
    h = 0.8 / len(opts)
    vals = np.array([[f(r) for r in out] for _, _, f in opts], float)
    lim = 1.25 * np.nanmax(np.abs(vals[:-1])) if np.isfinite(vals[:-1]).any() else 1000
    for i, (lab, col, f) in enumerate(opts):
        v = vals[i]
        yy = y + i * h - 0.4 + h / 2
        ax.barh(yy, np.clip(v, -lim, lim), h, color=col, label=lab.replace("_", " "))
        for yi, vi in zip(yy, v):
            if np.isfinite(vi) and abs(vi) > lim:
                ax.text(np.sign(vi) * lim * 0.98, yi, f"{vi:,.0f} ", va="center", ha="right" if vi > 0 else "left",
                        fontsize=7, color="white" if vi > 0 else "k")
    ax.set_xlim(-lim, lim)
    ax.axvline(0, color="k", lw=0.7)
    ax.set_yticks(y, names, fontsize=8); ax.invert_yaxis()
    ax.set_xlabel("mean net gain per hectare and year, 2005-2025 weather, today's prices and costs [zł/ha]")
    ax.set_title(f"{gmina}: what each option earns (+) or loses (-) after its costs", loc="left", fontsize=10)
    ax.legend(fontsize=7, ncol=3, loc="lower right")
    fig.tight_layout(); fig.savefig(OUT / f"parcels_{gmina}.png", dpi=120)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["fit", "parcels", "figure"])
    ap.add_argument("--gmina", default="Pniewy")
    ap.add_argument("--n", type=int, default=12)
    a = ap.parse_args()
    if a.what == "figure":
        parcel_figure(json.loads((OUT / f"parcels_{a.gmina}.json").read_text())["parcels"], a.gmina)
    elif a.what == "fit":
        fit()
    else:
        parcels(a.gmina, a.n)


if __name__ == "__main__":
    main()
