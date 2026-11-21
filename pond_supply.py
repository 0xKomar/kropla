"""Link pond SITES (parcel_terrain.py, LiDAR) to the parcel's dry-year water SHORTFALL (drought.py).

    uv run --no-sync python pond_supply.py [parcel_id ...]

For each pond candidate (1.5 m dam) near the parcel: daily pond balance 2004-2025 (catchment runoff
in; open-water evaporation, seepage and irrigation out) coupled with the parcel's crop water balance.
Reports how much of the dry-year deficit the pond covers, and reasonableness checks:
  * mass balance closes;
  * catchment runoff coefficient vs measured Polish arable catchments: 3.7 % of rain, 0-8.6 % by
    year on loess (Janicki et al. 2025), 3.1-8.8 % on an eroded loess slope (MDPI Water 10:1132);
  * how often the pond is empty by August;
  * band: low (CN -5, seepage x2) / high (CN +5, seepage x0.5).
Default parcels: the Skalbmierz test parcel (loess, rolling) and the worst-hit sampled Pniewy parcel.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from dzialki import drought as dr, groundwater as gw, ponds, sources
from dzialki.crops import crop_for_parcels
from drought_causes import TO_WGS, weather_series
import parcel_terrain as pt

OUT = Path("data/ponds"); OUT.mkdir(parents=True, exist_ok=True)
YEARS = list(range(2005, 2026))
DAM = 1.5
SIZES = [250, 500, 1000, 2000, 4000]                  # m3, dug pond 2 m deep
BAND = {"central": {}, "low": {"cn_shift": -5, "seep_scale": 2.0}, "high": {"cn_shift": 5, "seep_scale": 0.5}}


def default_parcels():
    """Test parcel + per gmina the worst dry-year deficit among sloping parcels (>1 ha): Skalbmierz
    (loess, runoff) gives the case where a pond can work, Pniewy (sand) the case where it cannot."""
    ids = ["260305_5.0022.271/2"]
    for g, min_slope in (("Skalbmierz", 0.04), ("Pniewy", 0.015)):
        f = Path(f"data/drought/{g}/parcels.csv")
        if f.exists():
            d = pd.read_csv(f)
            d = d[(d.area_ha > 1) & (d.slope > min_slope)].sort_values("dry_deficit_mm", ascending=False)
            if len(d):
                ids.append(d.parcel_id.iloc[0])
    return ids


def known_geometry(pid):
    """Parcel geometry from earlier drought runs (saves a ULDK call), EPSG:2180."""
    from shapely.geometry import shape
    from shapely.ops import transform
    from pyproj import Transformer
    to2180 = Transformer.from_crs(4326, 2180, always_xy=True).transform
    for f in Path("data/drought").glob("*/parcels.geojson"):
        for ft in json.loads(f.read_text())["features"]:
            if ft["properties"].get("parcel_id") == pid:
                return transform(to2180, shape(ft["geometry"]))
    return None


def parcel_inputs(pid, terr):
    g = terr["geom"]
    rp = g.representative_point()
    s = sources.soil_at(rp.x, rp.y) or {}
    layers = dr.profile_from_soil_map(s.get("textures"), s.get("markers"))
    if not layers:
        raise ValueError(f"{pid}: no soil-map texture")
    from shapely.geometry import mapping
    from shapely.ops import transform
    feat = [{"type": "Feature", "geometry": mapping(transform(TO_WGS.transform, g)), "properties": {"parcel_id": pid}}]
    cr = crop_for_parcels(feat, 2025).iloc[0]
    group = dr.CROP_GROUP.get(cr.crop_code, "winter_cereal")
    lon, lat = TO_WGS.transform(rp.x, rp.y)
    return {"parcel_id": pid, "layers": layers, "crop_code": cr.crop_code, "crop_group": group,
            "slope": math.tan(math.radians(terr["stats"]["mean_slope_deg"])),
            "wtd_m": float(gw.wtd_head_model([rp.x], [rp.y])[0]), "area_ha": g.area / 1e4,
            "smsr_category": dr.CATEGORY.get(layers[0][0], 3), "lon": lon, "lat": lat,
            "alt": float(np.nanmean(terr["stats"]["elev_min_max_m"]))}


def evaluate(pid):
    print(f"== {pid}", flush=True)
    terr = pt.analyze(pid, geom=known_geometry(pid))
    st = terr["stats"]
    par = parcel_inputs(pid, terr)
    w, stations = weather_series(par["lat"], par["lon"], [2004] + YEARS, par["alt"])
    print(f"  crop {par['crop_code']} ({par['crop_group']}), soil {par['layers']}, {par['area_ha']:.2f} ha, "
          f"slope {100 * par['slope']:.1f} %, {len(st['pond_candidates'])} pond sites", flush=True)
    res = {"parcel": {k: v for k, v in par.items() if k != "layers"} | {
        "layers": ";".join(f"{t}:{a}-{b}" for t, a, b in par["layers"]), "weather": stations}, "ponds": []}
    base = ponds.run(par, {"volume_m3": 0.0, "area_m2": 0.0, "catchment_ha": 0.0, "catchment_slope": par["slope"]},
                     w, YEARS, irrigate=False)["years"]
    dry = sorted(base.deficit_noirr.sort_values(ascending=False).index[:7])
    res["dry_years"] = dry
    res["dry_year_deficit_mm"] = round(float(base.loc[dry, "deficit_noirr"].mean()), 1)
    res["dry_year_deficit_m3"] = round(res["dry_year_deficit_mm"] * 10 * par["area_ha"])
    for pc in st["pond_candidates"]:
        b = next(x for x in pc["basin"] if x["dam_h_m"] == DAM)
        pond = {"volume_m3": b["volume_m3"], "area_m2": b["area_m2"], "catchment_ha": pc["contributing_area_ha"],
                "catchment_slope": par["slope"]}
        row = {"id": pc["id"], "on_parcel": pc["on_parcel"], "distance_to_parcel_m": pc["distance_to_parcel_m"],
               "dam_h_m": DAM, "volume_m3": b["volume_m3"], "surface_m2": b["area_m2"],
               "catchment_ha": pc["contributing_area_ha"]}
        for band, kw in BAND.items():
            r = ponds.run(par, pond, w, YEARS, **kw)
            y, dly = r["years"], r["daily"]
            # mass balance over the whole run (first day's storage is 0.5 V)
            ins = dly.inflow.sum() + dly.rain_pond.sum()
            outs = dly.evap.sum() + dly.seepage.sum() + dly.spill.sum() + (dly.irr_mm.sum() / 1000 * par["area_ha"] * 1e4 / ponds.IRR_EFF)
            mb = (ins - outs) - dly.S.iloc[-1]                       # pond starts empty
            row[band] = {
                "catchment_runoff_coeff_%": round(100 * float(y.q_catch_mm.sum() / y.rain_mm.sum()), 2),
                "catchment_runoff_coeff_by_year_%": [round(float(v), 1) for v in
                                                     (100 * y.q_catch_mm / y.rain_mm).quantile([0, .5, 1])],
                "inflow_m3_per_year": round(float(y.inflow.mean())),
                "evaporation_m3_per_year": round(float(y.evap.mean())),
                "seepage_m3_per_year": round(float(y.seepage.mean())),
                "storage_1jun_dry_years_%V": round(100 * float(y.loc[dry, "S_1jun_m3"].mean() / pond["volume_m3"]), 0),
                "empty_by_august_%_of_years": round(100 * float(y.empty_by_aug.mean())),
                "irrigation_dry_years_mm": round(float(y.loc[dry, "irr_mm"].mean()), 1),
                "irrigation_dry_years_m3": round(float(y.loc[dry, "irr_mm"].mean() * 10 * par["area_ha"])),
                "deficit_dry_years_without_mm": round(float(y.loc[dry, "deficit_noirr"].mean()), 1),
                "deficit_dry_years_with_mm": round(float(y.loc[dry, "deficit"].mean()), 1),
                "share_of_dry_year_deficit_covered_%": (round(100 * float(
                    1 - y.loc[dry, "deficit"].sum() / y.loc[dry, "deficit_noirr"].sum()))
                    if y.loc[dry, "deficit_noirr"].mean() >= 5 else None),   # None = no deficit, pond not needed
                "mass_balance_error_m3": round(float(mb), 3),
                # supply check: what the pond can physically deliver vs what was delivered
                "water_in_dry_years_m3": round(float((y.loc[dry, "inflow"] + y.loc[dry, "rain_pond"]).mean())),
                "dry_year_deficit_m3": round(float(y.loc[dry, "deficit_noirr"].mean() * 10 * par["area_ha"]))}
            if band == "central":
                row["_daily"] = dly
        c = row["central"]
        print(f"  {pc['id']}: {b['volume_m3']:.0f} m3, catchment {pc['contributing_area_ha']} ha -> runoff coeff "
              f"{c['catchment_runoff_coeff_%']} %, inflow {c['inflow_m3_per_year']} m3/yr, covers "
              f"{c['share_of_dry_year_deficit_covered_%']} % of the dry-year deficit "
              f"({row['low']['share_of_dry_year_deficit_covered_%']}-{row['high']['share_of_dry_year_deficit_covered_%']} %; "
              f"None = no deficit), "
              f"empty by Aug {c['empty_by_august_%_of_years']} % of years", flush=True)
        res["ponds"].append(row)
    # sizing: a DUG pond (2 m deep, vertical-ish sides) at the site with the largest catchment
    if st["pond_candidates"] and res["dry_year_deficit_mm"] >= 5:
        best = max(st["pond_candidates"], key=lambda x: x["contributing_area_ha"])
        res["sizing"] = {"site": best["id"], "catchment_ha": best["contributing_area_ha"], "depth_m": 2.0, "rows": []}
        for vol in SIZES:
            pond = {"volume_m3": vol, "area_m2": vol / 2.0, "catchment_ha": best["contributing_area_ha"],
                    "catchment_slope": par["slope"]}
            cov = {}
            for band, kw in BAND.items():
                y = ponds.run(par, pond, w, YEARS, **kw)["years"]
                cov[band] = round(100 * float(1 - y.loc[dry, "deficit"].sum() / y.loc[dry, "deficit_noirr"].sum()))
            res["sizing"]["rows"].append({"volume_m3": vol, "surface_m2": vol / 2.0,
                                          "surface_share_of_parcel_%": round(100 * vol / 2.0 / (par["area_ha"] * 1e4), 1),
                                          "covered_%": cov})
        print("  sizing (dug 2 m pond at", best["id"], "):",
              ", ".join(f"{r['volume_m3']} m3 -> {r['covered_%']['central']} %" for r in res["sizing"]["rows"]), flush=True)
    return res, terr


def figure(all_res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    n = len(all_res)
    fig, ax = plt.subplots(n, 3, figsize=(19, 4.5 * n), squeeze=False)
    for k, (res, _) in enumerate(all_res):
        a = ax[k, 0]
        for p in res["ponds"]:
            d = p["_daily"]
            a.plot(d.index, 100 * d.S / p["volume_m3"], lw=0.7, label=f"{p['id']} ({p['volume_m3']:.0f} m³, "
                                                                     f"{p['catchment_ha']} ha catchment)")
        for y in res["dry_years"]:
            a.axvspan(pd.Timestamp(y, 4, 1), pd.Timestamp(y, 9, 30), color="#E45756", alpha=0.08)
        a.set_ylabel("pond storage [% full]"); a.legend(fontsize=7, loc="lower left")
        a.set_title(f"{res['parcel']['parcel_id']} — {res['parcel']['crop_code']} on "
                    f"{res['parcel']['layers']}; red = dry seasons", loc="left", fontsize=9)
        a = ax[k, 1]
        ids = [p["id"] for p in res["ponds"]]
        x = np.arange(len(ids))
        wo = res["dry_year_deficit_mm"]
        wi = [p["central"]["deficit_dry_years_with_mm"] for p in res["ponds"]]
        lo = [p["low"]["deficit_dry_years_with_mm"] for p in res["ponds"]]
        hi = [p["high"]["deficit_dry_years_with_mm"] for p in res["ponds"]]
        a.bar(x, [wo] * len(ids), 0.6, color="#BBBBBB", label="dry-year deficit without pond")
        a.bar(x, wi, 0.6, color="#4C78A8", label="with pond irrigation (central)")
        lo_, hi_ = np.minimum(lo, hi), np.maximum(lo, hi)
        a.errorbar(x, wi, yerr=[np.clip(np.array(wi) - lo_, 0, None), np.clip(hi_ - np.array(wi), 0, None)],
                   fmt="none", ecolor="k", capsize=4, label="band (runoff / seepage)")
        for i, p in enumerate(res["ponds"]):
            sh = p['central']['share_of_dry_year_deficit_covered_%']
            a.text(i, wo * 1.02 + 1, "no deficit" if sh is None else f"{sh} %", ha="center", fontsize=9)
        a.set_xticks(x, ids); a.set_ylabel("mm per dry season"); a.legend(fontsize=7)
        a = ax[k, 2]
        sz = res.get("sizing")
        if sz:
            v = [r["volume_m3"] for r in sz["rows"]]
            for band, col in (("low", "#BBBBBB"), ("high", "#BBBBBB"), ("central", "#4C78A8")):
                a.plot(v, [r["covered_%"][band] for r in sz["rows"]], "o-" if band == "central" else "--",
                       color=col, label={"low": "band: less runoff, more seepage", "high": "band: more runoff, less seepage",
                                         "central": "central"}[band])
            a.set_xscale("log"); a.set_xticks(v, [str(x) for x in v]); a.minorticks_off()
            a.set_xlabel("dug pond volume, 2 m deep [m³]"); a.set_ylabel("dry-year deficit covered [%]")
            a.set_ylim(0, 100); a.legend(fontsize=7)
            a.set_title(f"Sizing at {sz['site']} ({sz['catchment_ha']} ha catchment)", loc="left", fontsize=9)
        else:
            a.text(0.5, 0.5, "no dry-year deficit: pond not needed" if res["dry_year_deficit_mm"] < 5 else "no site",
                   ha="center", va="center", transform=a.transAxes); a.set_axis_off()
        a.set_title(f"Parcel {res['parcel']['area_ha']:.1f} ha: share of dry-year deficit a 1.5 m pond covers",
                    loc="left", fontsize=9)
    fig.tight_layout(); fig.savefig(OUT / "pond_supply.png", dpi=110)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parcels", nargs="*")
    a = ap.parse_args()
    all_res = []
    for pid in a.parcels or default_parcels():
        try:
            all_res.append(evaluate(pid))
        except Exception as e:
            print(f"  ! {pid}: {e}")
    clean = [{**r, "ponds": [{k: v for k, v in p.items() if k != "_daily"} for p in r["ponds"]]} for r, _ in all_res]
    (OUT / "pond_supply.json").write_text(json.dumps(clean, indent=1, ensure_ascii=False, default=float))
    figure(all_res)
    print(json.dumps(clean, indent=1, ensure_ascii=False, default=float)[:200])


if __name__ == "__main__":
    main()
