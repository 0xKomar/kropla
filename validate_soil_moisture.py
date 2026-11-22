"""Validation harness for the soil-water bucket against IUNG-PIB ADMS probes (code review 2.6, P0 #5).

    uv run --no-sync python validate_soil_moisture.py

Replaces the comparisons of validate_obs.py / obs_experiments.py that matched DIFFERENT quantities
(root-zone 0-150 cm available water vs measured 10-100 cm storage; Ks < 1 at 55 % depletion vs
pF >= 4) and treated 234 point-years from 14 stations as independent.

Same quantities on both sides
  storage  model water in 10-100 cm [mm] vs measured 10-100 cm storage (station mean of the points).
           Model theta per mapped layer = theta_wp + f (theta_fc - theta_wp), f = AW / TAW of the bucket
           (a single bucket has no vertical profile: uniform relative depletion is ASSUMED).
  stress   days (1 Apr - 31 Jul) with pF >= 3 (readily available water used up) and pF >= 4 (near
           wilting) anywhere in 10-60 cm, model pF from the same theta via
           the layer's van Genuchten curve (Rosetta 3), measured = IUNG pF class >= 4 (same rule as
           poland_obs_pairs.py). Unit = station-year (mean over a station's points).
Metrics (fixed before looking at results): bias, RMSE, ubRMSE, r and anomaly r (storage: departures
  from each series' own mean seasonal cycle; stress: departures from the station mean). Cluster
  (station) bootstrap 90 % intervals.
Benchmarks that need no soil model: constant (mean of the OTHER stations), site mean (same station,
  OTHER years), linear KBW-61 (P - ET0, SMSR) fitted on the other stations, observed climatology
  (mean seasonal cycle of the other years), 30-day rain.
Held-out selection: the crop-curve variant is chosen on 13 stations and scored on the 14th
  (leave-one-station-out), because the current default curve was tuned on these same stations.
Outputs: data/validation/soil_moisture_validation.json, ..._station_years.csv, ..._daily.csv
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from dzialki import drought as dr, soilhydro
import obs_experiments as ox

OUT = Path("data/validation")
DAILY = Path("data/poland_obs/iung_adms/daily.csv.gz")
SEASON = (4, 9)            # storage comparison months
STRESS = ((4, 1), (7, 31))  # pF >= 4 window, as poland_obs_pairs.py
CURRENT = copy.deepcopy(dr.CROPS["winter_cereal"])
_CUR = {k: CURRENT[k] for k in ("nodes", "kc", "root_cm")}
VARIANTS = {"current_default": (_CUR, {}),                    # two layers + snow (P1 model)
            "single_bucket": (_CUR, {"single_bucket": True, "no_snow": True}),   # the P0 model
            "two_layer_no_snow": (_CUR, {"no_snow": True}),
            "single_bucket_root100": ({**_CUR, "root_cm": 100}, {"single_bucket": True, "no_snow": True}),
            "two_layer_root100": ({**_CUR, "root_cm": 100}, {}),
            "two_layer_root_weighted": (_CUR, {"uptake": "root_weighted"}),
            "two_layer_root_weighted_total": (_CUR, {"uptake": "total"}),
            **{k: (v[0], {**v[1], "single_bucket": True, "no_snow": True})
               for k, v in ox.VARIANTS.items() if k not in ("E3_tail+ini04", "root100")}}
RNG = np.random.default_rng(0)


# ------------------------------------------------------------------------------------- soil
_VG: dict[str, pd.Series] = {}


def vg(texture: str) -> pd.Series | None:
    if texture == "org":
        return None
    if texture not in _VG:
        sa, si, cl, bd, cf = dr.TEXTURE[texture]
        _VG[texture] = soilhydro.van_genuchten(pd.DataFrame([{"sand": sa, "silt": si, "clay": cl, "bdod": bd,
                                                              "cfvo": cf, "top_cm": 0, "bot_cm": 1}])).iloc[0]
    return _VG[texture]


def pf_of_theta(theta: np.ndarray, t: pd.Series) -> np.ndarray:
    m = 1 - 1 / t.n
    se = np.clip((theta - t.theta_r) / (t.theta_s - t.theta_r), 1e-6, 1.0)
    h = ((se ** (-1 / m) - 1) ** (1 / t.n)) / t.alpha_1_cm
    return np.log10(np.maximum(h, 1.0))


def layer_states(layers, f: np.ndarray, top: float, bot: float, f_sub: np.ndarray | None = None,
                 split_cm: float = dr.TOP_CM):
    """Model storage [mm] in top-bot cm and max pF over the layers in that depth range, from the
    relative available water f [days] (f_sub: below split_cm, for the two-layer model)."""
    if f_sub is not None:
        parts = [(layers, f, top, min(bot, split_cm)), (layers, f_sub, max(top, split_cm), bot)]
        sto, pf = np.zeros_like(f), np.full_like(f, -np.inf)
        for L, ff, a, b in parts:
            if b > a:
                s_, p_ = layer_states(L, ff, a, b)
                sto, pf = sto + s_, np.maximum(pf, p_)
        return sto, pf
    storage = np.zeros_like(f)
    pf = np.full_like(f, -np.inf)
    for tex, a, b in layers:
        lo, hi = max(a, top), min(b, bot)
        if hi <= lo:
            continue
        t = vg(tex)
        if t is None:                                     # organic: treat as never at pF 4
            storage += (0.6 * f + 0.2) * (hi - lo) * 10
            continue
        th = t.theta_wp + f * dr.awc_vol(tex)
        storage += th * (hi - lo) * 10
        pf = np.maximum(pf, pf_of_theta(th, t))
    return storage, pf


# ---------------------------------------------------------------------------------- metrics
def corr(a, b) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 5 or np.std(a[ok]) == 0 or np.std(b[ok]) == 0:
        return np.nan
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def scores(obs, pred, group=None) -> dict:
    obs, pred = np.asarray(obs, float), np.asarray(pred, float)
    ok = np.isfinite(obs) & np.isfinite(pred)
    o, p = obs[ok], pred[ok]
    e = p - o
    out = {"n": int(ok.sum()), "bias": float(e.mean()), "rmse": float(np.sqrt(np.mean(e ** 2))),
           "ubrmse": float(np.sqrt(max(np.mean(e ** 2) - e.mean() ** 2, 0))), "r": corr(o, p)}
    if group is not None:
        g = pd.Series(np.asarray(group)[ok])
        oa = o - pd.Series(o).groupby(g.values).transform("mean").to_numpy()
        pa = p - pd.Series(p).groupby(g.values).transform("mean").to_numpy()
        out["anomaly_r"] = corr(oa, pa)
    return out


def boot(df: pd.DataFrame, fn, n=1000) -> list[float]:
    st = df.station.unique()
    vals = []
    for _ in range(n):
        pick = RNG.choice(st, len(st))
        b = pd.concat([df[df.station == s].assign(station=f"{s}#{i}") for i, s in enumerate(pick)])
        v = fn(b)
        if np.isfinite(v):
            vals.append(v)
    if len(vals) < n // 2:
        return [None, None]
    return [round(float(np.percentile(vals, 5)), 3), round(float(np.percentile(vals, 95)), 3)]


def rnd(d):
    if isinstance(d, dict):
        return {k: rnd(v) for k, v in d.items()}
    if isinstance(d, list):
        return [rnd(v) for v in d]
    if isinstance(d, float):
        return None if not math.isfinite(d) else round(d, 3)
    return d


# ------------------------------------------------------------------------------------ data
def observed_stress() -> pd.DataFrame:
    """Station-year measured pF >= 4 days in 10-60 cm, 1 Apr - 31 Jul (mean over the points)."""
    d = pd.read_csv(DAILY, usecols=["station", "point", "indicator", "date", "depth_cm", "class"],
                    parse_dates=["date"])
    d = d[(d.indicator == "p") & d.depth_cm.between(10, 60)]
    d = d[(d.date.dt.month >= STRESS[0][0]) & (d.date.dt.month <= STRESS[1][0])]
    day = d.groupby(["station", "point", "date"])["class"].max().reset_index()
    day["year"] = day.date.dt.year
    py = day.groupby(["station", "point", "year"]).agg(days=("date", "size"),
                                                      pf3=("class", lambda c: int((c >= 3).sum())),
                                                      pf4=("class", lambda c: int((c >= 4).sum())))
    py = py[py.days >= 100].reset_index()        # nearly complete season only
    return py.groupby(["station", "year"]).agg(obs_pf3_days=("pf3", "mean"), obs_pf4_days=("pf4", "mean"),
                                               n_points=("point", "size")).reset_index()


def model_series(data, patch: dict, scenario: dict) -> dict[str, pd.DataFrame]:
    """Daily model storage 10-100 cm, pF max 10-60 cm and Ks per station for one variant."""
    dr.CROPS["winter_cereal"].update(patch)
    try:
        out = {}
        for d in data:
            w = d["weather"]
            P = pd.DataFrame([dict(layers=d["layers"], crop_group="winter_cereal", slope=0.0, wtd_m=np.nan)])
            S = dr.daily_states(P, w, scenario)
            if S["aw_top"] is not None:          # two layers: top 0-30 cm and the subsoil
                f = np.clip(S["aw_top"][0] / max(S["taw_top"][0], 1e-6), 0, 1)
                f_sub = np.clip((S["aw"][0] - S["aw_top"][0]) / max(S["taw"][0] - S["taw_top"][0], 1e-6), 0, 1)
            else:                                # one bucket: uniform relative depletion
                f, f_sub = np.clip(S["aw"][0] / max(S["taw"][0], 1e-6), 0, 1), None
            sto, _ = layer_states(d["layers"], f, 10, 100, f_sub)
            _, pf = layer_states(d["layers"], f, 10, 60, f_sub)
            out[d["station"]] = pd.DataFrame({"storage_mm": sto, "pf_max_10_60": pf, "ks": S["ks"][0]},
                                             index=w.index)
        return out
    finally:
        dr.CROPS["winter_cereal"].clear(); dr.CROPS["winter_cereal"].update(copy.deepcopy(CURRENT))


def seasonal_anomaly(s: pd.Series) -> pd.Series:
    """Departure from the series' own mean day-of-year cycle (31-day smoothed)."""
    clim = s.groupby(s.index.dayofyear).mean()
    clim = clim.reindex(range(1, 367)).interpolate(limit_direction="both")
    clim = pd.Series(np.convolve(np.r_[clim.values[-15:], clim.values, clim.values[:15]], np.ones(31) / 31, "valid"),
                     index=clim.index)
    return s - clim.reindex(s.index.dayofyear).to_numpy()


def stress_table(data, M, obs_st) -> pd.DataFrame:
    rows = []
    for d in data:
        m, w = M[d["station"]], d["weather"]
        kbw = (w.precip - w.et0).rolling(61).sum()
        for y in range(2020, 2026):
            win = slice(pd.Timestamp(y, *STRESS[0]), pd.Timestamp(y, *STRESS[1]))
            mm = m.loc[win]
            rows.append({"station": d["station"], "year": y, "model_pf3_days": float((mm.pf_max_10_60 >= 3).sum()),
                         "model_pf4_days": float((mm.pf_max_10_60 >= 4).sum()),
                         "model_ks_lt1_days": float((mm.ks < 1).sum()), "kbw61_mean": float(kbw.loc[win].mean())})
    t = pd.DataFrame(rows).merge(obs_st, on=["station", "year"], how="inner")
    return t


def daily_table(data, M) -> pd.DataFrame:
    rows = []
    for d in data:
        o = d["obs"].groupby("date").storage_mid_mm.mean()
        o = o[(o.index.month >= SEASON[0]) & (o.index.month <= SEASON[1])]
        if len(o) < 100:
            continue
        w = d["weather"]
        m = M[d["station"]].storage_mm
        kbw = (w.precip - w.et0).rolling(61).sum()
        r30 = w.precip.rolling(30).sum()
        # climatology of the OTHER years at the same station (leave-one-year-out)
        clim = pd.Series(np.nan, index=o.index)
        for y in o.index.year.unique():
            other = o[o.index.year != y]
            c = other.groupby(other.index.dayofyear).mean()
            cur = o.index.year == y
            clim[cur] = c.reindex(o.index[cur].dayofyear).to_numpy()
        rows.append(pd.DataFrame({"station": d["station"], "date": o.index, "obs_storage_mm": o.values,
                                  "model_storage_mm": m.reindex(o.index).values,
                                  "obs_anom": seasonal_anomaly(o).values,
                                  "model_anom": seasonal_anomaly(m.reindex(o.index)).values,
                                  "kbw61": kbw.reindex(o.index).values, "rain30": r30.reindex(o.index).values,
                                  "climatology_loyo": clim.values}))
    return pd.concat(rows, ignore_index=True)


# -------------------------------------------------------------------------------- evaluation
def stress_scores(t: pd.DataFrame, col="model_pf4_days", obs="obs_pf4_days") -> dict:
    return scores(t[obs], t[col], t.station)


def stress_benchmarks(t: pd.DataFrame, k: int) -> tuple[dict, pd.DataFrame]:
    t, o = t.copy(), f"obs_pf{k}_days"
    t[f"constant_loso_pf{k}"] = [t[t.station != s][o].mean() for s in t.station]
    t[f"site_mean_loyo_pf{k}"] = [t[(t.station == s) & (t.year != y)][o].mean() for s, y in zip(t.station, t.year)]
    for s in t.station.unique():
        tr, te = t[t.station != s], t.station == s
        b = np.polyfit(tr.kbw61_mean, tr[o], 1)
        t.loc[te, f"kbw61_linear_loso_pf{k}"] = np.polyval(b, t.loc[te, "kbw61_mean"])
    names = ("constant_loso", "site_mean_loyo", "kbw61_linear_loso")
    out = {n: stress_scores(t, f"{n}_pf{k}", o) for n in names}
    out["site_mean_loyo"]["anomaly_r"] = None   # negative by construction (the left-out year is in the mean)
    return out, t


def daily_scores(D: pd.DataFrame) -> dict:
    per = []
    for s, g in D.groupby("station"):
        per.append({"station": s, "r_model": corr(g.obs_storage_mm, g.model_storage_mm),
                    "anomaly_r_model": corr(g.obs_anom, g.model_anom),
                    "r_kbw61": corr(g.obs_storage_mm, g.kbw61), "anomaly_r_kbw61": corr(g.obs_anom, seasonal_anomaly(
                        pd.Series(g.kbw61.values, index=pd.DatetimeIndex(g.date))).values),
                    "r_rain30": corr(g.obs_storage_mm, g.rain30),
                    "r_climatology_loyo": corr(g.obs_storage_mm, g.climatology_loyo),
                    **{f"{k}_mm": v for k, v in scores(g.obs_storage_mm, g.model_storage_mm).items() if k != "r"}})
    P = pd.DataFrame(per)
    med = {c: float(P[c].median()) for c in P.columns if c.startswith(("r_", "anomaly_r_"))}
    abs_ = scores(D.obs_storage_mm, D.model_storage_mm)
    return {"n_stations": int(len(P)), "median_over_stations": med,
            "share_stations_model_beats_kbw61_r_%": float(100 * (P.r_model > P.r_kbw61).mean()),
            "share_stations_model_beats_kbw61_anomaly_r_%": float(100 * (P.anomaly_r_model > P.anomaly_r_kbw61).mean()),
            "storage_mm_pooled": {k: abs_[k] for k in ("bias", "rmse", "ubrmse")},
            "constant_site_mean_rmse_mm (benchmark for ubRMSE)": float(D.groupby("station").obs_storage_mm.std().median()),
            "median_r_90ci": boot(D, lambda b: b.groupby("station").apply(
                lambda g: corr(g.obs_storage_mm, g.model_storage_mm), include_groups=False).median())}, P


def main():
    data = ox.inputs()
    obs_st = observed_stress()
    runs = {name: model_series(data, patch, sc) for name, (patch, sc) in VARIANTS.items()}
    tables = {name: stress_table(data, M, obs_st) for name, M in runs.items()}
    res = {"n_stations": len(data), "n_station_years": int(len(tables["current_default"])),
           "note": "winter cereal assumed on every probe point (crop unknown); station positions are village "
                   "centroids; IUNG values are digitised classes (uncalibrated probes, so absolute storage bias "
                   "is not interpretable; ubRMSE and r are)"}

    # 1 stress days, same pF threshold on both sides, station-years
    T = tables["current_default"]
    Tb = T
    res["stress_station_year"] = {}
    for k in (3, 4):
        o, mcol = f"obs_pf{k}_days", f"model_pf{k}_days"
        bench, Tb = stress_benchmarks(Tb, k)
        res["stress_station_year"][f"pF>={k}"] = {
            "obs_mean_days": float(T[o].mean()),
            "model": {name: stress_scores(t, mcol, o) | {"mean_days": float(t[mcol].mean())}
                      for name, t in tables.items()},
            "benchmarks": bench,
            "current_default_90ci": {
                "rmse": boot(T, lambda b: scores(b[o], b[mcol])["rmse"]),
                "r": boot(T, lambda b: corr(b[o], b[mcol])),
                "anomaly_r": boot(T, lambda b: scores(b[o], b[mcol], b.station)["anomaly_r"])}}
    res["stress_station_year"]["old_comparison: model Ks<1 days vs obs pF>=4 days (different quantities)"] = (
        stress_scores(T, "model_ks_lt1_days", "obs_pf4_days") | {"mean_days": float(T.model_ks_lt1_days.mean())})
    res["stress_station_year"]["model Ks<1 days vs obs pF>=3 days (both = readily available water used up)"] = (
        stress_scores(T, "model_ks_lt1_days", "obs_pf3_days"))

    # 2 held-out choice of the crop curve (leave one station out, criterion: station-year RMSE, pF >= 3)
    held, chosen = [], []
    crit = lambda t: scores(t.obs_pf3_days, t.model_pf3_days)["rmse"]
    for s in T.station.unique():
        best = min(tables, key=lambda k: crit(tables[k][tables[k].station != s]))
        chosen.append(best)
        held.append(tables[best][tables[best].station == s])
    H = pd.concat(held)
    res["held_out_variant_choice"] = {"criterion": "station-year RMSE of pF>=3 days on the other 13 stations",
                                      "chosen_counts": pd.Series(chosen).value_counts().to_dict(),
                                      "held_out_scores": stress_scores(H, "model_pf3_days", "obs_pf3_days"),
                                      "current_default_in_sample": stress_scores(T, "model_pf3_days", "obs_pf3_days")}

    # 3 daily storage 10-100 cm
    D = daily_table(data, runs["current_default"])
    res["storage_10_100cm_daily"], per_station = daily_scores(D)
    res["storage_10_100cm_daily_by_variant_median_r"] = {
        name: float(daily_scores(daily_table(data, M))[1].r_model.median()) for name, M in runs.items()}

    # verdict lines (plain, from the numbers)
    st = res["stress_station_year"]["pF>=3"]
    m, b = st["model"]["current_default"], st["benchmarks"]
    sd = res["storage_10_100cm_daily"]["median_over_stations"]
    res["verdict"] = {
        "pf3_stress_rmse_model_vs_best_benchmark": [m["rmse"], min(v["rmse"] for v in b.values())],
        "pf3_stress_anomaly_r_model_vs_kbw61": [m["anomaly_r"], b["kbw61_linear_loso"]["anomaly_r"]],
        "pf4_days_model_vs_obs": [res["stress_station_year"]["pF>=4"]["model"]["current_default"]["mean_days"],
                                  res["stress_station_year"]["pF>=4"]["obs_mean_days"]],
        "storage_median_r_model_vs_kbw61": [sd["r_model"], sd["r_kbw61"]],
        "storage_median_anomaly_r_model_vs_kbw61": [sd["anomaly_r_model"], sd["anomaly_r_kbw61"]]}

    OUT.mkdir(parents=True, exist_ok=True)
    Tb.round(2).to_csv(
        OUT / "soil_moisture_validation_station_years.csv", index=False)
    per_station.round(3).to_csv(OUT / "soil_moisture_validation_stations.csv", index=False)
    (OUT / "soil_moisture_validation.json").write_text(json.dumps(rnd(res), indent=1, ensure_ascii=False,
                                                                  allow_nan=False))
    print(json.dumps(rnd(res), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
