"""Test the four suspected causes of poor SWAP+WOFOST skill on COBORU trials.

    uv run --no-sync python four_tests.py

1 soil       reported field soil class (I-VI -> texture -> Rosetta) instead of SoilGrids
2 groundwater constant water table at 1.5 m instead of free drainage
3 weather    skill vs distance from trial to nearest IMGW station
4 non-water  disease / lodging / winter scores from the same reports vs simulated water stress
All model variants use the calibrated crop parameters (rooting 200 cm, h3 -1000/-2000 cm).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

import coboru_calibrate as cc
import coboru_validate as cv
from dzialki.stations import STATIONS, km

OUT = Path("data/coboru/four_tests"); OUT.mkdir(parents=True, exist_ok=True)
CAL = {"tsum1_add": 0, "rdc": 200, "hlim3h": -1000, "hlim3l": -2000}
VARIANTS = {"A_soilgrids_free": CAL,
            "B_class_free": {**CAL, "soil": "class"},
            "C_soilgrids_gw150": {**CAL, "gwl": -150},
            "D_class_gw150": {**CAL, "soil": "class", "gwl": -150}}
AGRO = ["septoria_a1", "brown_rust_a1", "mildew_a1", "tan_spot_a1", "lodging_a1", "winter_state_a1"]


def skill(d, obs="yield_a2", sim="sim_dt"):
    o, s = d[obs], d[sim]
    a = d.assign(o=o - d.groupby("loc")[obs].transform("mean"), s=s - d.groupby("loc")[sim].transform("mean"))
    multi = d.groupby("loc").year.transform("size") >= 3
    sm = d.groupby("loc")[[obs, sim]].mean()
    return {"n": int(len(d)), "rmse": round(float(np.sqrt(((s - o) ** 2).mean())), 1),
            "bias": round(float((s - o).mean()), 1), "r_all": round(float(o.corr(s)), 2),
            "r_between_sites": round(float(sm[obs].corr(sm[sim])), 2),
            "r_within_site": round(float(a[multi].o.corr(a[multi].s)), 2),
            "water_loss_%": round(float(100 * (1 - s.sum() / d.sim_pot_dt.sum())), 1)}


def loo_r2(X, y):
    X = np.c_[np.ones(len(y)), X]; pred = np.empty(len(y))
    for i in range(len(y)):
        k = np.arange(len(y)) != i
        b, *_ = np.linalg.lstsq(X[k], y[k], rcond=None); pred[i] = X[i] @ b
    return float(1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum())


def main():
    rows = cv.labelled_sites()
    rows["klasa_n"] = rows.klasa.map(cv.norm_class)
    recs = rows.to_dict("records")
    runs, summary = {}, {}
    for name, v in VARIANTS.items():
        d = cc.run(recs, v)
        runs[name] = d
        summary[name] = skill(d)
        print(name, summary[name], flush=True)

    # common site-years for fair comparison
    keys = set.intersection(*[set(zip(d["loc"], d.year)) for d in runs.values()])
    for name, d in runs.items():
        runs[name] = d[[k in keys for k in zip(d["loc"], d.year)]].copy()
        summary[name + "_common"] = skill(runs[name])

    # --- 1 soil: does the reported class itself carry yield information?
    A = runs["A_soilgrids_free"]
    cls_rank = {k: i for i, k in enumerate(["I", "II", "IIIA", "IIIB", "IVA", "IVB", "V", "VI"])}
    A["class_rank"] = A.klasa.map(cv.norm_class).map(cls_rank)
    summary["test1_soil"] = {
        "r(measured a2, class rank) [neg = better class higher yield]":
            round(float(A.yield_a2.corr(A.class_rank)), 2),
        "r(SoilGrids AWC, class rank)": round(float(A.awc_0_100_mm.corr(A.class_rank)), 2),
        "class_vs_soilgrids_common": {k: summary[k + "_common"] for k in ("A_soilgrids_free", "B_class_free")}}

    # --- 2 groundwater: which sites improve with a 1.5 m water table?
    C = runs["C_soilgrids_gw150"].set_index(["loc", "year"])
    Ai = A.set_index(["loc", "year"])
    err = pd.DataFrame({"abs_err_free": (Ai.sim_dt - Ai.yield_a2).abs(),
                        "abs_err_gw": (C.sim_dt - C.yield_a2).abs()}).groupby(level=0).mean()
    err["improvement"] = err.abs_err_free - err.abs_err_gw
    err = err.sort_values("improvement", ascending=False)
    err.round(1).to_csv(OUT / "test2_groundwater_by_site.csv")
    summary["test2_groundwater"] = {
        "sites_improved": int((err.improvement > 0).sum()), "sites_total": int(len(err)),
        "top5_improved": err.head(5).round(1).reset_index().to_dict("records"),
        "zulawy_sites(Dębina,Lisewo,Radostowo)": err[err.index.str.match(r"(Dębina|Lisewo|Radostowo)")]
        .round(1).reset_index().to_dict("records")}

    # --- 3 weather distance
    def dist(r):
        return min(km(r.lat, r.lon, la, lo) for _, la, lo in STATIONS.values())
    A["station_km"] = A.apply(dist, axis=1)
    A["dist_class"] = pd.cut(A.station_km, [0, 20, 40, 200], labels=["<20 km", "20-40 km", ">40 km"])
    summary["test3_weather_distance"] = {str(k): skill(g) for k, g in A.groupby("dist_class", observed=True)
                                         if g["loc"].nunique() >= 3}

    # --- 4 non-water factors vs simulated water stress (within-site anomalies of measured a1 yield)
    D = A.copy()
    D["water_stress"] = 1 - D.sim_dt / D.sim_pot_dt
    for c in ["yield_a1", "water_stress"] + AGRO:
        D[c + "_anom"] = D[c] - D.groupby("loc")[c].transform("mean")
    res4 = {"single_factor_r_with_yield_a1_anomaly": {}}
    for c in ["water_stress"] + AGRO:
        ok = D[c + "_anom"].notna() & D.yield_a1_anom.notna()
        if ok.sum() >= 30:
            res4["single_factor_r_with_yield_a1_anomaly"][c] = {
                "r": round(float(D.loc[ok, c + "_anom"].corr(D.loc[ok, "yield_a1_anom"])), 2), "n": int(ok.sum())}
    core = ["septoria_a1", "brown_rust_a1", "mildew_a1"]
    S = D.dropna(subset=[c + "_anom" for c in core] + ["yield_a1_anom", "water_stress_anom"])
    y = S.yield_a1_anom.to_numpy()
    res4["loo_R2_on_common_rows"] = {
        "n": int(len(S)),
        "water_stress_only": round(loo_r2(S[["water_stress_anom"]].to_numpy(), y), 2),
        "diseases_only(septoria,brown rust,mildew)": round(loo_r2(S[[c + "_anom" for c in core]].to_numpy(), y), 2),
        "both": round(loo_r2(S[["water_stress_anom"] + [c + "_anom" for c in core]].to_numpy(), y), 2)}
    # variance decomposition of measured yields: site vs year vs rest
    full = cv.labelled_sites()
    tot = full.yield_a2.var()
    site_sh = full.groupby("loc").yield_a2.transform("mean").var() / tot
    year_sh = full.groupby("year").yield_a2.transform("mean").var() / tot
    res4["variance_share_of_a2_yield"] = {"site_mean": round(float(site_sh), 2), "year_mean": round(float(year_sh), 2)}
    res4["a2_minus_a1_mean_dt"] = round(float((full.yield_a2 - full.yield_a1).mean()), 1)
    summary["test4_non_water"] = res4

    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False, default=float))
    print(json.dumps({k: v for k, v in summary.items() if k.startswith("test")}, indent=1, ensure_ascii=False,
                     default=float))
    figure(runs, A, D, err, summary)


def figure(runs, A, D, err, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 2, figsize=(15, 11))
    # 1+2 variants
    names = list(VARIANTS)
    m = [summary[n + "_common"] for n in names]
    x = np.arange(len(names))
    a = ax[0, 0]
    a.bar(x - 0.2, [v["rmse"] for v in m], 0.4, label="RMSE vs a2 [dt/ha]", color="#4C78A8")
    a.bar(x + 0.2, [v["water_loss_%"] for v in m], 0.4, label="simulated water loss [%]", color="#F58518")
    for i, v in enumerate(m):
        a.text(i, max(v["rmse"], v["water_loss_%"]) + 1, f"r={v['r_all']}\nbetween={v['r_between_sites']}\n"
               f"within={v['r_within_site']}", ha="center", fontsize=8)
    a.set_xticks(x, ["A SoilGrids\nfree drain", "B soil class\nfree drain", "C SoilGrids\nwater table 1.5 m",
                     "D soil class\nwater table 1.5 m"], fontsize=9)
    a.legend(fontsize=8); a.set_title("Tests 1-2: soil input and groundwater (same site-years)", loc="left")
    # 2 per-site groundwater effect
    a = ax[0, 1]
    e = err.sort_values("improvement")
    a.barh([s.split(" (")[0] for s in e.index], e.improvement,
           color=np.where(e.improvement > 0, "#54A24B", "#E45756"))
    a.axvline(0, color="k", lw=0.6); a.tick_params(axis="y", labelsize=6)
    a.set_xlabel("reduction of mean |error| with 1.5 m water table [dt/ha]")
    a.set_title("Test 2: which sites behave as if groundwater-fed", loc="left")
    # 3 distance
    a = ax[1, 0]
    t3 = summary["test3_weather_distance"]
    ks = list(t3)
    a.bar(ks, [t3[k]["r_within_site"] for k in ks], color="#B279A2", label="within-site r")
    a.bar(ks, [t3[k]["r_all"] for k in ks], color="#4C78A8", alpha=0.5, width=0.4, label="r all")
    for i, k in enumerate(ks):
        a.text(i, 0.02, f"n={t3[k]['n']}\nRMSE {t3[k]['rmse']}", ha="center", fontsize=8)
    a.axhline(0, color="k", lw=0.6); a.legend(fontsize=8)
    a.set_title("Test 3: skill vs distance to nearest IMGW station", loc="left")
    # 4 factors
    a = ax[1, 1]
    r4 = summary["test4_non_water"]["single_factor_r_with_yield_a1_anomaly"]
    lab = list(r4)
    a.barh(lab, [r4[k]["r"] for k in lab], color=["#F58518" if k == "water_stress" else "#54A24B" for k in lab])
    for i, k in enumerate(lab):
        a.text(0, i, f"  n={r4[k]['n']}", va="center", fontsize=8)
    a.axvline(0, color="k", lw=0.6)
    lo = summary["test4_non_water"]["loo_R2_on_common_rows"]
    vs = summary["test4_non_water"]["variance_share_of_a2_yield"]
    a.set_xlabel("correlation with within-site yield anomaly (a1); disease/lodging scores: 9 = none")
    a.set_title(f"Test 4: water stress vs disease/lodging (LOO R²: water {lo['water_stress_only']}, "
                f"diseases {lo['diseases_only(septoria,brown rust,mildew)']}, both {lo['both']}; "
                f"n={lo['n']})\nvariance of yields: site {vs['site_mean']:.0%}, year {vs['year_mean']:.0%}",
                loc="left", fontsize=9)
    fig.suptitle("Four tests of why SWAP+WOFOST misses COBORU trial yields", x=0.01, ha="left", fontsize=13)
    fig.tight_layout(); fig.savefig(OUT / "four_tests.png", dpi=115)


if __name__ == "__main__":
    main()
