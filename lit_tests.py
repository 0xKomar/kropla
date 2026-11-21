"""Plug-test literature parameters (no fitting) on COBORU trials.
Soil: HYPRES class PTFs (Wösten et al. 1999). Drought stress: Taylor & Ashcroft (1972) via
SWAP 4 manual App. 8 (small grains: vegetative -400/-500 cm, ripening -8000/-12000 cm, h3l capped at SWAP limit -10000);
FAO/Feddes cereals -500/-900. Root depth 200 cm, TSUM1 unchanged."""
import json
from pathlib import Path
import numpy as np, pandas as pd
import coboru_calibrate as cc, coboru_validate as cv, four_tests as ft

OUT = Path("data/coboru/lit_tests"); OUT.mkdir(parents=True, exist_ok=True)
R = {"tsum1_add": 0, "rdc": 200}
V = {"B_rosetta_class_h1000": {**R, "hlim3h": -1000, "hlim3l": -2000, "soil": "class"},
     "H1_hypres_h500": {**R, "hlim3h": -500, "hlim3l": -900, "soil": "hypres"},
     "H2_hypres_h1000": {**R, "hlim3h": -1000, "hlim3l": -2000, "soil": "hypres"},
     "H3_hypres_TAripening": {**R, "hlim3h": -8000, "hlim3l": -10000, "soil": "hypres"},
     "H4_classhypres_h1000": {**R, "hlim3h": -1000, "hlim3l": -2000, "soil": "class_hypres"},
     "H5_rosetta_TAripening": {**R, "hlim3h": -8000, "hlim3l": -10000},
     "H6_classhypres_TAripening": {**R, "hlim3h": -8000, "hlim3l": -10000, "soil": "class_hypres"}}


def main():
    recs = cv.labelled_sites().to_dict("records")
    runs = {k: cc.run(recs, v) for k, v in V.items()}
    keys = set.intersection(*[set(zip(d["loc"], d.year)) for d in runs.values()])
    lab = cv.labelled_sites()
    site_mean_cal = lab[lab.year <= 2020].groupby("loc").yield_a2.mean()
    res = {}
    for k, d in runs.items():
        d = d[[x in keys for x in zip(d["loc"], d.year)]].copy()
        t = d[d.year >= 2021]
        base = t["loc"].map(site_mean_cal)
        ok = base.notna()
        res[k] = {"all_years": ft.skill(d), "test_2021_25": ft.skill(t),
                  "test_rmse_site_mean_baseline": round(float(np.sqrt(((t.yield_a2 - base)[ok] ** 2).mean())), 1),
                  "test_rmse_model_bias_corrected": round(float(np.sqrt((((t.sim_dt - (d[d.year <= 2020].sim_dt - d[d.year <= 2020].yield_a2).mean()) - t.yield_a2) ** 2).mean())), 1)}
        print(k, res[k], flush=True)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
