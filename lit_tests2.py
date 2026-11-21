"""Add observed-phenology correction (TSUM1 +100 °C·d, heading dates) to the best literature setup."""
import json, numpy as np, pandas as pd
from pathlib import Path
import coboru_calibrate as cc, coboru_validate as cv, four_tests as ft
R = {"rdc": 200, "hlim3h": -8000, "hlim3l": -10000, "soil": "class_hypres"}
V = {"H6": {**R, "tsum1_add": 0}, "H7_tsum100": {**R, "tsum1_add": 100},
     "H8_tsum1+100_tsum2-100": {**R, "tsum1_add": 100, "tsum2_add": -100}}


def main():
    recs = cv.labelled_sites().to_dict("records")
    runs = {k: cc.run(recs, v) for k, v in V.items()}
    keys = set.intersection(*[set(zip(d["loc"], d.year)) for d in runs.values()])
    res = {}
    for k, d in runs.items():
        d = d[[x in keys for x in zip(d["loc"], d.year)]].copy()
        anth = (pd.to_datetime(d.sim_anthesis) - (pd.to_datetime(d.heading_a1) + pd.Timedelta(days=7))).dt.days
        wax = (pd.to_datetime(d.sim_maturity) - pd.to_datetime(d.wax_a1)).dt.days
        res[k] = {"all": ft.skill(d), "test": ft.skill(d[d.year >= 2021]), "anthesis_err_d": round(float(anth.mean()), 1),
                  "maturity_minus_wax_ripeness_d": round(float(wax.mean()), 1)}
        print(k, res[k], flush=True)
    Path("data/coboru/lit_tests/summary_tsum.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
