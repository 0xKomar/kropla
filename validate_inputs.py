"""Independent checks of the drought model's INPUTS (datasets from reports/Farm model validation datasets.md).

    uv run --no-sync python validate_inputs.py [phenology] [weather] [groundwater]

1 phenology   COBORU heading / wax-ripeness dates vs the fixed winter-cereal Kc calendar, and how
              much the dry-year deficit moves if the calendar shifts by the observed year-to-year spread
2 weather     leave-one-station-out: rebuild each IMGW synop station's daily weather from its 3 nearest
              neighbours (as the model does for a gmina) and compare season rain, Penman-Monteith ET0 and
              the reference-parcel deficit with the station's own measurements
3 groundwater EUGM (Gomez et al. 2026, Zenodo 21891416) monthly levels of Polish unconfined wells:
              seasonal/dry-year water-table swings vs the model's static water table and its ±2.1 m band;
              do the years the model calls dry show up as groundwater drought (SGI)?
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from dzialki import drought as dr, model, swapweather
from dzialki.stations import STATIONS, km

OUT = Path("data/validation"); OUT.mkdir(parents=True, exist_ok=True)
YEARS = list(range(2005, 2026))
# lowland stations in the light-soil west/centre (hourly data mostly cached from yield_links)
TARGETS = [330, 418, 435, 345, 230, 300, 310, 400, 250, 360, 375, 465]


def ref_parcels():
    """Reference parcels used to translate weather into deficit: winter cereal on loam and on sand."""
    return pd.DataFrame([dict(layers=[("gl", 0, 250)], crop_group="winter_cereal", slope=0.0, hydro_group="C", wtd_m=np.nan),
                         dict(layers=[("ps", 0, 250)], crop_group="winter_cereal", slope=0.0, hydro_group="A", wtd_m=np.nan),
                         dict(layers=[("ps", 0, 250)], crop_group="maize", slope=0.0, hydro_group="A", wtd_m=np.nan)])


def weather(st_w, lat, years):
    m = swapweather.weather_for_swap(st_w, years, lat, measured=True)
    w = pd.DataFrame({"tmax": m.TMAX, "tmin": m.TMIN, "rs_mj": m.RAD / 1000, "ea_kpa": m.HUM,
                      "wind": m.WIND, "precip": m.RAIN})
    w["et0"] = model.et0_penman_monteith(w, lat, alt=100)
    return w


def season_sums(w, years):
    s = {}
    for y in years:
        p = w.loc[f"{y}-03-01":f"{y}-07-20"]
        s[y] = {"rain": p.precip.sum(), "et0": p.et0.sum()}
    return pd.DataFrame(s).T


# ------------------------------------------------------------------------------------------ 1
def phenology():
    d = pd.read_csv("data/coboru/labelled_site_years.csv", parse_dates=["heading_a1", "wax_a1", "harvest"])
    h, wx = d.heading_a1.dt.dayofyear, d.wax_a1.dt.dayofyear
    per_year = d.assign(h=h).groupby("year").h.median()
    res = {"heading_doy": {"n": int(h.notna().sum()), "median": float(h.median()),
                           "p10_p90": h.quantile([.1, .9]).tolist()},
           "wax_ripeness_doy": {"n": int(wx.notna().sum()), "median": float(wx.median())},
           "year_median_heading_range_days": float(per_year.max() - per_year.min()),
           "model_calendar_doy": {"full_canopy_start": 135, "senescence_start": 176, "end": 201}}
    # sensitivity: shift the whole winter-cereal calendar by -8 / +8 days on the Pniewy weather
    from drought_causes import weather_series
    w, _ = weather_series(52.51, 16.25, [2004] + YEARS, 97)
    base = dr.CROPS["winter_cereal"]["nodes"]
    out = {}
    for shift in (-8, 0, 8):
        dr.CROPS["winter_cereal"]["nodes"] = [tuple((pd.Timestamp(2021, m, dd) + pd.Timedelta(days=shift)).timetuple()[1:3])
                                              for m, dd in base]
        r = dr.run_decomposition(ref_parcels().iloc[:2], w, YEARS)
        out[shift] = r["deficit"]
    dr.CROPS["winter_cereal"]["nodes"] = base
    dry = [2005, 2008, 2011, 2018, 2019, 2022, 2025]
    di = np.isin(YEARS, dry)
    res["dry_year_deficit_shift_sensitivity_mm (loam, sand)"] = {
        f"{s:+d} days": out[s][:, di].mean(axis=1).round(1).tolist() for s in out}
    return res


# ------------------------------------------------------------------------------------------ 2
def weather_loo():
    rows, defs = [], []
    P = ref_parcels()
    for t in TARGETS:
        name, lat, lon = STATIONS[t]
        others = sorted((c for c in STATIONS if c != t), key=lambda c: km(lat, lon, *STATIONS[c][1:]))[:3]
        st_w = [(c, 1 / max(km(lat, lon, *STATIONS[c][1:]), 1) ** 2) for c in others]
        try:
            w_obs = weather([(t, 1.0)], lat, [2004] + YEARS)
            w_idw = weather(st_w, lat, [2004] + YEARS)
        except Exception as e:
            print(f"  ! {name}: {e}"); continue
        so, si = season_sums(w_obs, YEARS), season_sums(w_idw, YEARS)
        do = dr.run_decomposition(P, w_obs, YEARS)["deficit"]
        di = dr.run_decomposition(P, w_idw, YEARS)["deficit"]
        dist = np.mean([km(lat, lon, *STATIONS[c][1:]) for c in others])
        for k, y in enumerate(YEARS):
            rows.append({"station": name, "year": y, "neighbour_km": round(dist), "rain_obs": so.rain[y],
                         "rain_idw": si.rain[y], "et0_obs": so.et0[y], "et0_idw": si.et0[y],
                         **{f"def_{lab}_obs": do[j, k] for j, lab in enumerate(["loam_wc", "sand_wc", "sand_maize"])},
                         **{f"def_{lab}_idw": di[j, k] for j, lab in enumerate(["loam_wc", "sand_wc", "sand_maize"])}})
        print(f"  {name}: neighbours {[STATIONS[c][0] for c in others]} ({dist:.0f} km)", flush=True)
    t = pd.DataFrame(rows)
    t.round(2).to_csv(OUT / "weather_loo.csv", index=False)

    def stat(o, p):
        o, p = t[o], t[p]
        # anomaly r: year-to-year signal within each station
        oa = o - t.groupby("station")[o.name].transform("mean"); pa = p - t.groupby("station")[p.name].transform("mean")
        return {"bias": round(float((p - o).mean()), 1), "rmse": round(float(np.sqrt(((p - o) ** 2).mean())), 1),
                "sd_between_years_obs": round(float(o.groupby(t.station).std().mean()), 1),
                "r_year_anomaly": round(float(oa.corr(pa)), 2)}
    res = {"stations": int(t.station.nunique()), "station_years": len(t),
           "mean_neighbour_distance_km": round(float(t.groupby("station").neighbour_km.first().mean())),
           "season_rain_mm (1 Mar-20 Jul)": stat("rain_obs", "rain_idw"),
           "season_et0_mm": stat("et0_obs", "et0_idw")}
    for lab in ["loam_wc", "sand_wc", "sand_maize"]:
        res[f"deficit_{lab}_mm"] = stat(f"def_{lab}_obs", f"def_{lab}_idw")
        # does IDW weather pick the same dry years (top third) as the station itself?
        hits = []
        for s, g in t.groupby("station"):
            k = max(3, len(g) // 3)
            hits.append(len(set(g.nlargest(k, f"def_{lab}_obs").year) & set(g.nlargest(k, f"def_{lab}_idw").year)) / k)
        res[f"deficit_{lab}_mm"]["dry_year_agreement_%"] = round(100 * float(np.mean(hits)))
    return res


# ------------------------------------------------------------------------------------------ 3
def groundwater():
    D = Path("data/raw/eugm")
    mp = pd.read_csv(D / "EUGM_mp.csv")
    mp = mp[mp.id_mp.str.startswith("PL") & (mp.AquiferType == "unconfined")]
    g = pd.read_csv(D / "pl_gwl.csv", usecols=["id_mp", "TimeInstant", "Value", "SGI"], parse_dates=["TimeInstant"])
    g = g[g.id_mp.isin(mp.id_mp)].dropna(subset=["Value"])
    # level sign: depth below surface or head? decide from the metadata elevation
    med = g.groupby("id_mp").Value.median()
    elev = mp.set_index("id_mp").elevation.reindex(med.index)
    is_head = (med - elev).abs() < med.abs()          # value close to ground elevation -> head
    depth = g.copy()
    depth["depth"] = np.where(depth.id_mp.map(is_head), depth.id_mp.map(elev) - depth.Value, depth.Value.abs())
    depth["year"] = depth.TimeInstant.dt.year
    depth["month"] = depth.TimeInstant.dt.month
    w = depth[(depth.year >= 2005) & (depth.year <= 2025)]
    per = w.groupby("id_mp").agg(mean_depth=("depth", "mean"))
    seas = w.groupby(["id_mp", "month"]).depth.mean().unstack()
    per["seasonal_swing_m"] = seas.max(axis=1) - seas.min(axis=1)
    per["deepest_month"] = seas.idxmax(axis=1)
    yr = w[w.month.isin([7, 8, 9])].groupby(["id_mp", "year"]).depth.mean().unstack()
    clim = yr.mean(axis=1)
    dry = [2018, 2019, 2022]
    per["dry_year_drop_m"] = yr[[c for c in dry if c in yr]].mean(axis=1) - clim
    shallow = per[per.mean_depth <= 4]
    # do model-dry years (Pniewy / Skalbmierz) match low groundwater? SGI Jul-Sep mean, all PL unconfined wells
    sgi = w[w.month.isin([7, 8, 9])].groupby("year").SGI.mean()
    res = {"n_unconfined_wells_with_data": int(per.shape[0]),
           "level_convention_detected": {"head": int(is_head.sum()), "depth": int((~is_head).sum())},
           "mean_depth_m_median": round(float(per.mean_depth.median()), 2),
           "seasonal_swing_m": {"median": round(float(per.seasonal_swing_m.median()), 2),
                                "p90": round(float(per.seasonal_swing_m.quantile(.9)), 2),
                                "shallow_wells_le_4m_median": round(float(shallow.seasonal_swing_m.median()), 2)
                                if len(shallow) else None},
           "deepest_month_mode": int(per.deepest_month.mode().iloc[0]),
           "dry_years_2018_19_22_drop_vs_mean_m": {"median": round(float(per.dry_year_drop_m.median()), 2),
                                                   "p90": round(float(per.dry_year_drop_m.quantile(.9)), 2),
                                                   "shallow_wells_le_4m": round(float(shallow.dry_year_drop_m.median()), 2)
                                                   if len(shallow) else None},
           "model_band_m": 2.1}
    from pyproj import Transformer
    to3035 = Transformer.from_crs(4326, 3035, always_xy=True)
    xy = mp.set_index("id_mp")[["xutm", "yutm"]]
    for gm, (lat, lon) in {"Pniewy": (52.51, 16.25), "Skalbmierz": (50.32, 20.40)}.items():
        f = Path(f"data/drought/{gm}/years.csv")
        if not f.exists():
            continue
        x, y = to3035.transform(lon, lat)
        # EUGM 'xutm' holds northing and 'yutm' easting (LAEA axis order); try both and keep the closer
        d1 = np.hypot(xy.xutm - y, xy.yutm - x); d2 = np.hypot(xy.xutm - x, xy.yutm - y)
        dist = d1 if d1.min() < d2.min() else d2
        near = dist[dist < 80_000].index
        s_loc = w[w.id_mp.isin(near) & w.month.isin([7, 8, 9])].groupby("year").SGI.mean()
        yrs = pd.read_csv(f).set_index("year")
        both = yrs.join(s_loc.rename("sgi"), how="inner").join(sgi.rename("sgi_pl"), how="inner")
        res[f"{gm}_vs_groundwater_drought"] = {
            "wells_within_80km": int(len(near)),
            "r_model_deficit_vs_local_SGI_JulSep": round(float(both.mean_deficit_mm.corr(both.sgi)), 2),
            "r_model_deficit_vs_national_SGI_JulSep": round(float(both.mean_deficit_mm.corr(both.sgi_pl)), 2),
            "mean_local_SGI_model_dry_years": round(float(both.loc[both.dry_year, "sgi"].mean()), 2),
            "mean_local_SGI_other_years": round(float(both.loc[~both.dry_year, "sgi"].mean()), 2),
            "years": f"{both.index.min()}-{both.index.max()}"}
    per.round(2).to_csv(OUT / "eugm_wells.csv")
    sgi.round(2).to_csv(OUT / "eugm_sgi_jas.csv")
    return res


def main():
    which = sys.argv[1:] or ["phenology", "weather", "groundwater"]
    f = OUT / "inputs_summary.json"
    res = json.loads(f.read_text()) if f.exists() else {}
    for k in which:
        print(f"== {k}", flush=True)
        res[k] = {"phenology": phenology, "weather": weather_loo, "groundwater": groundwater}[k]()
        print(json.dumps(res[k], indent=1, ensure_ascii=False), flush=True)
        f.write_text(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
