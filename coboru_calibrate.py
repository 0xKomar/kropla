"""Calibrate SWAP+WOFOST on COBORU trials 2016-2020, test on 2021-2025.

    uv run --no-sync python coboru_calibrate.py

Parameters (physically motivated, small grid):
  tsum1_add   +0 / +100 °C·d   temperature sum to anthesis (model flowered ~11 d early)
  rdc         120 / 160 / 200 cm  max rooting depth (deep soils: wheat roots reach 1.5-2 m)
  hlim3h/l    (-500,-900) / (-1000,-2000) cm  onset of drought stress in root water uptake
Objective: RMSE of simulated (14 % moisture) vs measured a2 yield on calibration years.
"""
from __future__ import annotations

import itertools
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

import coboru_validate as cv

OUT = Path("data/coboru")
CAL, TEST = range(2016, 2021), range(2021, 2026)
GRID = [{"tsum1_add": t, "rdc": r, "hlim3h": h3h, "hlim3l": h3l}
        for t, r, (h3h, h3l) in itertools.product([0, 100], [120, 160, 200], [(-500, -900), (-1000, -2000)])]


def run(rows, variant, workers=10):
    out = []
    with ProcessPoolExecutor(workers) as ex:
        futs = [ex.submit(cv.simulate, r, variant) for r in rows]
        for f in as_completed(futs):
            try:
                out.append(f.result())
            except Exception as e:
                print("  !", str(e)[:120])
    d = pd.DataFrame(out)
    if "error" in d:
        d = d[d.error.isna()]
    d["sim_dt"] = d.sim_grain_wl_kg_dm / 0.86 / 100
    d["sim_pot_dt"] = d.sim_grain_pot_kg_dm / 0.86 / 100
    return d


def metrics(d):
    o, s = d.yield_a2, d.sim_dt
    anth = (pd.to_datetime(d.sim_anthesis) - (pd.to_datetime(d.heading_a1) + pd.Timedelta(days=7))).dt.days
    an = d.assign(o=o - d.groupby("loc").yield_a2.transform("mean"), s=s - d.groupby("loc").sim_dt.transform("mean"))
    multi = d.groupby("loc").year.transform("size") >= 3
    return {"n": len(d), "rmse": round(float(np.sqrt(((s - o) ** 2).mean())), 1),
            "bias": round(float((s - o).mean()), 1), "r": round(float(o.corr(s)), 2),
            "r_within_site": round(float(an[multi].o.corr(an[multi].s)), 2),
            "water_loss_%": round(float(100 * (1 - d.sim_dt.sum() / d.sim_pot_dt.sum())), 1),
            "anthesis_err_d": round(float(anth.mean()), 1)}


def main():
    sites = cv.labelled_sites()
    rows = sites.to_dict("records")
    cal = [r for r in rows if r["year"] in CAL]
    test = [r for r in rows if r["year"] in TEST]
    print(f"calibration {len(cal)} site-years, test {len(test)} site-years")
    res = []
    for v in GRID:
        m = metrics(run(cal, v))
        res.append({**v, **m})
        print(v, m, flush=True)
    R = pd.DataFrame(res).sort_values("rmse")
    R.to_csv(OUT / "calibration_grid.csv", index=False)
    best = {k: R.iloc[0][k].item() for k in ("tsum1_add", "rdc", "hlim3h", "hlim3l")}
    base = {"tsum1_add": 0, "rdc": 120, "hlim3h": -500, "hlim3l": -900}
    summary = {"best_params": best}
    for name, v in (("baseline", base), ("calibrated", best)):
        dt = run(test, v)
        dt.to_csv(OUT / f"test_{name}.csv", index=False)
        summary[f"test_2021_2025_{name}"] = metrics(dt)
        summary[f"cal_2016_2020_{name}"] = R[(R.tsum1_add == v["tsum1_add"]) & (R.rdc == v["rdc"]) &
                                            (R.hlim3h == v["hlim3h"])].iloc[0][
            ["n", "rmse", "bias", "r", "r_within_site", "water_loss_%", "anthesis_err_d"]].to_dict()
    (OUT / "calibration_summary.json").write_text(json.dumps(summary, indent=2, default=float))
    print(json.dumps(summary, indent=1, default=float))
    figure(summary)


def figure(summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    b = pd.read_csv(OUT / "test_baseline.csv"); c = pd.read_csv(OUT / "test_calibrated.csv")
    fig, ax = plt.subplots(1, 3, figsize=(17, 5.4))
    for a, d, name in ((ax[0], b, "baseline"), (ax[1], c, "calibrated")):
        m = summary[f"test_2021_2025_{name}"]
        a.scatter(d.yield_a2, d.sim_dt, s=18, c=d.year, cmap="viridis", vmin=2021, vmax=2025)
        a.plot([0, 160], [0, 160], "k--", lw=0.8); a.set_xlim(0, 160); a.set_ylim(0, 160)
        a.set_xlabel("COBORU measured a2 yield [dt/ha]"); a.set_ylabel("simulated [dt/ha, 14% H2O]")
        a.set_title(f"{name} — TEST 2021-25 (n={m['n']})\nr={m['r']}, bias={m['bias']}, RMSE={m['rmse']}, "
                    f"within-site r={m['r_within_site']}", loc="left", fontsize=10)
    G = pd.read_csv(OUT / "calibration_grid.csv")
    lab = [f"T+{int(r.tsum1_add)} R{int(r.rdc)} h{int(r.hlim3h)}" for r in G.itertuples()]
    ax[2].barh(lab, G.rmse, color="#4C78A8"); ax[2].invert_yaxis()
    ax[2].set_xlabel("RMSE vs a2 on calibration years 2016-2020 [dt/ha]")
    ax[2].set_title("Calibration grid (best on top)", loc="left", fontsize=10)
    fig.suptitle("SWAP+WOFOST winter wheat vs COBORU trials: calibrated on 2016-2020, tested on 2021-2025",
                 x=0.01, ha="left", fontsize=12)
    fig.tight_layout(); fig.savefig(OUT / "calibration.png", dpi=120)


if __name__ == "__main__":
    main()
