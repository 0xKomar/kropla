"""Site-specific water table (Fan et al. 2017 map, checked against PIG-PIB wells) in the
COBORU trial simulations. Compares with uniform 1.5 m and free drainage (four_tests.py)."""
import json
from pathlib import Path
import numpy as np, pandas as pd
import coboru_calibrate as cc, coboru_validate as cv, four_tests as ft
from dzialki import groundwater as gw

OUT = Path("data/coboru/four_tests")
CAL = ft.CAL


def main():
    rows = cv.labelled_sites(); recs = rows.to_dict("records")
    V = {"B_class_free": {**CAL, "soil": "class"}, "C_soilgrids_gw150": {**CAL, "gwl": -150},
         "E_class_fanwtd": {**CAL, "soil": "class", "gwl": "fan"},
         "G_class_headwtd": {**CAL, "soil": "class", "gwl": "head"},
     "G2_class_headwtd_strict": {**CAL, "soil": "class", "gwl": "head_strict"}}
    runs = {k: cc.run(recs, v) for k, v in V.items()}
    keys = set.intersection(*[set(zip(d["loc"], d.year)) for d in runs.values()])
    res = {}
    for k, d in runs.items():
        runs[k] = d[[x in keys for x in zip(d["loc"], d.year)]]
        res[k] = ft.skill(runs[k])
        print(k, res[k])
    # do sites that gained from a 1.5 m water table have a shallow modelled water table?
    imp = pd.read_csv(OUT / "test2_groundwater_by_site.csv")
    loc = rows.groupby("loc")[["lat", "lon"]].first()
    imp["fan_wtd_m"] = gw.wtd_at(loc.loc[imp["loc"], "lon"], loc.loc[imp["loc"], "lat"])
    res["r(improvement from 1.5 m GW, Fan depth)"] = round(float(imp.improvement.corr(imp.fan_wtd_m, method="spearman")), 2)
    res["sites_by_fan_class"] = imp.groupby(pd.cut(imp.fan_wtd_m, [0, 2, 4, 100], right=False,
                                                    labels=["<2 m", "2-4 m", ">4 m"]), observed=True).improvement.agg(["size", "mean"]).round(1).to_dict()
    (OUT / "groundwater_test.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
