"""Does the dense IMGW rain-gauge network improve local rain - and the water balance?

    uv run --no-sync python rain_gauges_test.py

1 leave-one-gauge-out (2010-2025): season rain (1 Mar - 20 Jul) at well-reporting gauges predicted from
  (a) the 4 nearest other gauges within 25 km (dzialki/raingauges.py) and (b) the 3 nearest synop stations
  (what the model used so far); RMSE, bias and year-anomaly r vs the gauge's own record
2 IUNG soil-moisture probes 2020-2025: daily r of the drought model with synop rain vs gauge rain
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd

from dzialki import drought as dr, raingauges as rg, swapweather
from dzialki.stations import STATIONS, km
import obs_experiments as oe
import validate_obs as vo

OUT = Path("data/validation"); OUT.mkdir(parents=True, exist_ok=True)
YEARS = list(range(2005, 2026))


def synop_rain(years):
    cols = {}
    for c in STATIONS:
        parts = []
        for y in years:
            try:
                parts.append(swapweather.imgw_daily_full(c, y).precip)
            except Exception:
                pass
        if parts:
            cols[c] = pd.concat(parts)
    return pd.DataFrame(cols)


def synop_idw(S, lat, lon, n=3):
    near = sorted(S.columns, key=lambda c: km(lat, lon, STATIONS[c][1], STATIONS[c][2]))[:n]
    w = np.array([1 / max(km(lat, lon, STATIONS[c][1], STATIONS[c][2]), 1) ** 2 for c in near])
    v = S[near].to_numpy(float); ok = np.isfinite(v)
    return pd.Series((np.where(ok, v, 0) * w).sum(1) / np.maximum((ok * w).sum(1), 1e-12), index=S.index)


def season(s, y):
    return s.loc[f"{y}-03-01":f"{y}-07-20"].sum(min_count=100)


def main():
    D = rg.daily(YEARS)
    pos = rg.gauge_positions(rg.names())
    print(f"{D.shape[1]} gauges with data, {len(pos)} located (GeoNames, unambiguous)", flush=True)
    S = synop_rain(YEARS)
    # well-reporting gauges 2010-2025
    cov = D.loc["2010":"2025"].notna().mean()
    good = pos[pos.code.isin(cov[cov > 0.9].index)].sample(300, random_state=1) if (cov > 0.9).sum() > 300 else pos
    rows = []
    for g in good.itertuples():
        obs = D[g.code]
        dense = rg.idw_rain(D, pos, g.lat, g.lon, exclude=g.code)
        syn = synop_idw(S, g.lat, g.lon).reindex(D.index)
        nn = rg.km(g.lat, g.lon, pos.lat.to_numpy(), pos.lon.to_numpy()); nn = np.sort(nn[nn > 0.01])[:1]
        for y in range(2010, 2026):
            o, a, b = season(obs, y), season(dense, y), season(syn, y)
            if np.isfinite([o, a, b]).all():
                rows.append({"code": g.code, "year": y, "obs": o, "gauges": a, "synop": b,
                             "nearest_gauge_km": float(nn[0]) if len(nn) else np.nan,
                             "nearest_synop_km": min(km(g.lat, g.lon, la, lo) for _, la, lo in STATIONS.values())})
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "rain_gauges_loo.csv", index=False)

    def stat(col):
        e = t[col] - t.obs
        oa = t.obs - t.groupby("code").obs.transform("mean"); pa = t[col] - t.groupby("code")[col].transform("mean")
        return {"bias_mm": round(float(e.mean()), 1), "rmse_mm": round(float(np.sqrt((e ** 2).mean())), 1),
                "r_year_anomaly": round(float(oa.corr(pa)), 2)}
    res = {"gauges_tested": int(t.code.nunique()), "gauge_years": len(t),
           "median_nearest_other_gauge_km": round(float(t.groupby("code").nearest_gauge_km.first().median()), 1),
           "median_nearest_synop_km": round(float(t.groupby("code").nearest_synop_km.first().median()), 1),
           "season_rain_from_gauges": stat("gauges"), "season_rain_from_synop": stat("synop"),
           "sd_between_years_mm": round(float(t.groupby("code").obs.std().mean()), 1)}
    print(json.dumps(res, indent=1), flush=True)

    # 2 IUNG probes: synop rain vs gauge rain in the drought model
    data = oe.inputs()
    st = pd.read_csv(vo.OBS / "iung_stations.csv").set_index("station")
    dr.CROPS.clear(); dr.CROPS.update(copy.deepcopy(oe.BASE))
    out = {}
    for label in ("synop", "gauges"):
        rs, kb = [], []
        for d in data:
            w = d["weather"].copy()
            if label == "gauges":
                lat, lon = st.loc[d["station"], ["lat", "lon"]]
                g = rg.idw_rain(D, pos, lat, lon).reindex(w.index)
                w["precip"] = g.where(g.notna(), w.precip)
            P = pd.DataFrame([dict(layers=d["layers"], crop_group="winter_cereal", slope=0.0, wtd_m=np.nan)])
            aw = pd.Series(dr.daily_states(P, w)["aw"][0], index=w.index)
            kbw = (w.precip - w.et0).rolling(61).sum()
            for pt, gg in d["obs"].groupby("point"):
                gg = gg.set_index("date").sort_index(); gg = gg[(gg.index.month >= 4) & (gg.index.month <= 9)]
                if len(gg) < 100:
                    continue
                o = vo.z(gg.storage_mid_mm).to_numpy()
                rs.append(vo.corr(o, vo.z(aw.reindex(gg.index)).to_numpy()))
                kb.append(vo.corr(o, vo.z(kbw.reindex(gg.index)).to_numpy()))
        out[label] = {"model_median_r": round(float(np.nanmedian(rs)), 3),
                      "kbw_median_r": round(float(np.nanmedian(kb)), 3), "points": len(rs)}
    res["iung_daily_r"] = out
    print(json.dumps(out, indent=1))
    (OUT / "rain_gauges_summary.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
