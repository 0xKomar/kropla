"""Check every water option on every parcel of a gmina, in water (dry-year mm) and money (zł/ha/yr).

    uv run --no-sync python farm_options.py --gmina Pniewy
    uv run --no-sync python farm_options.py --gmina Skalbmierz

Parcels: data/drought/<gmina>/parcels.csv (drought_causes.py sample, declared 2025 crops, soil map).
Weather: IMGW synop 2004-2025 at the gmina (as drought_causes.py). Yield response, prices and costs:
dzialki/economics.py (low / central / high response = GUS fit / mean / FAO-33).

Options
  1 crop     : each of the 9 GUS-priced crops that suits the parcel's IUNG soil complex
               (agricultural suitability), the best one vs the declared crop
    sowing   : spring crops (spring cereals, maize, potato, sugar beet) sown 10 days earlier
  2 soil     : catch crops / organic matter (+10 mm storage), no-till with residue mulch
               (soil evaporation -15 %), subsoiling on light soils (roots +20 cm)
  3 runoff   : keeping runoff on the field (contour tillage, grass strips)
  4 pond     : value of a m3 of irrigation water on the parcel vs the cost of a m3 stored in a
               dug pond (pond_supply.py: runoff-fed ponds work on loess / loam, not on sand)
  5 spring   : covered by the mulch and earlier-sowing scenarios (moisture conservation)
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd

from dzialki import drought as dr, economics as ec
from farm_economics import IRRIGATION, YEARS, parse_layers

OUT = Path("data/economics")
SPRING_GROUPS = {"spring_cereal", "maize", "potato", "sugar_beet"}
# IUNG agricultural soil complexes (kompleksy przydatności rolniczej) where each crop is normally
# grown [U: typical suitability from IUNG complex descriptions, to be refined with IUNG tables]
SUITS = {"wheat": {1, 2, 3, 4, 8}, "rapeseed": {1, 2, 3, 4, 8}, "sugar_beet": {1, 2, 4},
         "barley": {1, 2, 3, 4, 8}, "maize_grain": {1, 2, 3, 4, 5, 8}, "potatoes": {1, 2, 3, 4, 5, 6},
         "triticale": {2, 3, 4, 5, 6, 8, 9}, "oats": {3, 4, 5, 6, 8, 9}, "rye": {4, 5, 6, 7, 9}}
# option -> (scenario, running cost zł/ha/yr, applies(row) , cost basis)
OPTIONS = {
    "catch_crops_som": ({"taw_add_mm": 10.0}, 0.0, lambda r: True,
                        "catch crop ~450 zł/ha/yr offset by the 'międzyplony' eco-scheme (~464 zł/ha); "
                        "+1 % SOM ~ +10 mm storage builds over years (hypothesis, ITP-PIB rule of thumb)"),
    "no_till_mulch": ({"evap_cut": 0.15}, -300.0, lambda r: True,
                      "no ploughing saves ~137 zł/ha (WODR 2025 ploughing) + 'uproszczone systemy uprawy' "
                      "eco-scheme ~263 zł/ha - extra herbicide ~100 zł/ha; evaporation -15 % at ~30 % residue "
                      "cover (FAO-56). Polish trials: water storage not consistently higher (13-yr Jelcz-Laskowice)"),
    "subsoiling": ({"root_add_cm": 20.0}, 90.0, lambda r: r.smsr_category <= 2,
                   "deep loosening ~350 zł/ha every ~4 years [U]; yield gains reported on light soils only "
                   "(Trzecki & Niemczyk), so offered only on SMSR soil categories 1-2"),
    "retain_runoff": ({"no_runoff": True}, 100.0, lambda r: r.slope >= 0.02,
                      "contour tillage / grass strips [U]; only parcels with slope >= 2 %"),
}
POND_COST_ZL_M3 = (10.0, 20.0, 30.0)          # excavation per m3 (muratordom 2026: 10-30 zł/m3)
POND_YIELD_PER_M3 = (1.0, 0.5, 0.3)
PUMPING_ZL_M3 = 0.74                          # energy + water-use labour, as for the hose reel (economics.py)           # m3 delivered per m3 of pond per year (pond_supply: ~0.5 in dry years)


def complex_no(k) -> int | None:
    s = str(k)
    return int(s[0]) if s[:1].isdigit() and not s.endswith("z") else None


def shifted(group: str, days: int) -> dict:
    c = copy.deepcopy(dr.CROPS[group])
    c["nodes"] = [tuple((pd.Timestamp(2001, m, d) + pd.Timedelta(days=days)).timetuple()[1:3]) for m, d in c["nodes"]]
    return c


class Gmina:
    def __init__(self, gmina: str):
        from drought_causes import weather_series
        d = pd.read_csv(f"data/drought/{gmina}/parcels.csv")
        d = d[(d.crop_group != "grass") & d.layers.notna()].reset_index(drop=True)
        d["complex"] = d.kompleks.map(complex_no)
        d["crop"] = d.crop_code.map(ec.FROM_CODE)
        self.d = d
        self.unit = ec.voivodeship_unit(str(d.parcel_id.iloc[0])[:2])
        self.w, self.stations = weather_series(d.lat.mean(), d.lon.mean(), [YEARS[0] - 1] + YEARS,
                                               float(np.nanmedian(d.z_m)))
        self.years = dr.usable_years(self.w, YEARS)
        self.dropped = sorted(set(YEARS) - set(self.years))
        self.woj = str(d.parcel_id.iloc[0])[:2]
        self.resp = ec.load_response()
        pn = {c: ec.price_now(c, self.unit) for c in ec.CROPS}
        self.price = {c: v["zl_dt"] for c, v in pn.items()}
        self.price_low = {c: v["low"] for c, v in pn.items()}       # 10 % of 2015-2025 prices
        self.trend = {c: ec.trend_yield(c, self.unit, self.years[-1]) for c in ec.CROPS}
        self.P = pd.DataFrame({"layers": d.layers.map(parse_layers), "slope": d.slope.fillna(0.0),
                               "wtd_m": d.wtd_m})

    def x(self, crop: str, sc: dict | None = None, rows=None, calendar: dict | None = None):
        """Relative deficit [parcel, year] and the season sums for `crop` on all (or some) parcels."""
        P = self.P if rows is None else self.P.iloc[rows].reset_index(drop=True)
        P = P.assign(crop_group=ec.CROPS[crop]["group"])
        saved = None
        if calendar:
            g = ec.CROPS[crop]["group"]
            saved, dr.CROPS[g] = dr.CROPS[g], calendar
        try:
            r = dr.actual_deficit(P, self.w, self.years, sc)
        finally:
            if saved is not None:
                dr.CROPS[ec.CROPS[crop]["group"]] = saved
        return 1 - r["eta"] / np.maximum(r["etc"], 1e-6), r

    def margin(self, crop: str, x: np.ndarray, k: int = 1, x_base: np.ndarray | None = None) -> np.ndarray:
        """Margin with deficit x; x_base = the rainfed deficit the option starts from (level)."""
        lo, *_ = rng = ec.ky_range(crop, self.resp)
        y = ec.parcel_yields(x if x_base is None else x_base, x, self.trend[crop],
                             ec.typical_x(crop, self.resp, self.woj), lo, rng[k])
        return ec.margin(y, crop, self.price[crop], typical_yield=self.trend[crop])


def low_price_margin(G, crop, m):
    """Margin at the low (10 %) price of 2015-2025: margin is linear in price for a given yield."""
    fixed, per_dt = ec.crop_costs(crop, G.trend[crop])     # same costs as G.margin
    y = (m - ec.A0.subsidy_zl_ha + fixed) / (G.price[crop] - per_dt)
    return m - y * (G.price[crop] - G.price_low[crop])


def dry_mask(x: np.ndarray) -> np.ndarray:
    m = x.mean(axis=0)
    return m >= np.sort(m)[-max(3, len(m) // 3)]


def run(gmina: str):
    G = Gmina(gmina)
    d = G.d
    n = len(d)
    rows = []
    # ---- 1. crop choice: margin of every suitable crop on every parcel ------------------------
    M = {c: {k: G.margin(c, G.x(c)[0], k) for k in (0, 1, 2)} for c in ec.CROPS}
    for i, r in d.iterrows():
        ok = [c for c in ec.CROPS if r.complex in SUITS[c]] if r.complex else list(ec.CROPS)
        if r.crop in ec.CROPS and r.crop not in ok:      # keeping the declared crop is always an option
            ok.append(r.crop)
        cereal_ok = [c for c in ok if c not in ("potatoes", "sugar_beet") or c == r.crop]
        rec = {"parcel_id": r.parcel_id, "area_ha": round(r.area_ha, 2), "n_points": int(r.n_points),
               "crop_code": r.crop_code, "crop": r.crop, "complex": r.complex, "soil": r.layers,
               "smsr_category": int(r.smsr_category), "slope_%": round(100 * r.slope, 1)}
        mean = {c: float(M[c][1][i].mean()) for c in ok}
        rec["suitable_crops"] = ok
        rec["margin_by_crop_zl_ha"] = {c: round(v) for c, v in sorted(mean.items(), key=lambda kv: -kv[1])}
        for tag, pool in (("best", ok), ("best_without_root_crops", cereal_ok)):
            if pool:
                b = max(pool, key=lambda c: mean[c])
                rec[tag] = {"crop": b, "margin_zl_ha": round(mean[b]),
                            "margin_at_low_price_zl_ha": round(low_price_margin(G, b, mean[b])),
                            "robust": all(max(pool, key=lambda c: M[c][k][i].mean()) == b for k in (0, 2))}
        if r.crop in ec.CROPS:
            cur = float(M[r.crop][1][i].mean())
            rec["current_margin_zl_ha"] = round(cur)
            rec["current_margin_at_low_price_zl_ha"] = round(low_price_margin(G, r.crop, cur))
            rec["current_margin_worst_zl_ha"] = round(float(M[r.crop][1][i].min()))
            for tag in ("best", "best_without_root_crops"):
                if tag in rec:
                    rec[tag]["gain_vs_current_zl_ha"] = round(rec[tag]["margin_zl_ha"] - cur)
                    lo_hi = [float(M[rec[tag]["crop"]][k][i].mean() - M[r.crop][k][i].mean()) for k in (0, 2)]
                    rec[tag]["gain_range_zl_ha"] = [round(min(lo_hi)), round(max(lo_hi))]
        rows.append(rec)
    priced = [i for i in range(n) if d.crop[i] in ec.CROPS]
    print(f"{gmina}: {n} arable parcels, {len(priced)} with a GUS-priced crop", flush=True)

    # ---- 2/3/5. management options on the declared (priced) crop -------------------------------
    by_crop = {}
    for i in priced:
        by_crop.setdefault(d.crop[i], []).append(i)
    for crop, idx in by_crop.items():
        x0, r0 = G.x(crop, rows=idx)
        dm = dry_mask(x0)
        m0 = {k: G.margin(crop, x0, k) for k in (0, 1, 2)}
        scen = dict(OPTIONS)
        group = ec.CROPS[crop]["group"]
        if group in SPRING_GROUPS:
            scen["earlier_sowing_10d"] = ({}, 0.0, lambda r: True,
                                          "no cost; spring frost risk and soil trafficability limit it "
                                          "(IUNG: late sowing of spring barley costs >20 % yield in some years)")
        for name, (sc, cost, applies, basis) in scen.items():
            cal = shifted(group, -10) if name == "earlier_sowing_10d" else None
            x1, r1 = G.x(crop, sc, rows=idx, calendar=cal)
            for j, i in enumerate(idx):
                if not applies(d.iloc[i]):
                    continue
                g = {k: float((G.margin(crop, x1[j:j + 1], k, x0[j:j + 1]) - m0[k][j:j + 1]).mean()) - cost
                     for k in (0, 1, 2)}
                rows[i].setdefault("options", {})[name] = {
                    "dry_year_water_mm": round(float((r0["deficit"][j] - r1["deficit"][j])[dm].mean()), 1),
                    "dry_year_deficit_share_change_pts": round(float(100 * (x1[j] - x0[j])[dm].mean()), 1),
                    "water_part_zl_ha_yr": round(g[1] + cost),
                    "net_zl_ha_yr": round(g[1]), "range_zl_ha_yr": [round(min(g[0], g[2])), round(max(g[0], g[2]))],
                    "cost_zl_ha_yr": cost, "basis": basis}
        # ---- 4. pond: value of irrigation water vs cost of stored water ------------------------
        xi, ri = G.x(crop, {"irrigation": IRRIGATION}, rows=idx)
        for j, i in enumerate(idx):
            net_m3 = float(ri["irr"][j].mean() * 10)
            if net_m3 < 50:
                continue
            val = {k: float((G.margin(crop, xi[j:j + 1], k, x0[j:j + 1]) - m0[k][j:j + 1]).mean()) / net_m3
                   for k in (0, 1, 2)}
            tex = d.layers[i].split(":")[0]
            runoff_fed = dr.CATEGORY.get(dr.norm_texture(tex) or tex, 3) >= 3
            rows[i]["pond"] = {"water_value_zl_per_m3": round(val[1], 2),
                               "water_value_range": [round(min(val[0], val[2]), 2), round(max(val[0], val[2]), 2)],
                               "irrigation_need_m3_ha_yr": round(net_m3), "runoff_fed_pond_possible": bool(runoff_fed)}
    # stored-water cost band (excavation annuity over 25 years per m3 delivered per year)
    ann = ec.annuity(1.0, ec.A0.discount_rate, 25)
    pond_cost = {lab: round(c * ann / f, 2) for lab, c, f in
                 zip(("low", "central", "high"), POND_COST_ZL_M3, POND_YIELD_PER_M3)}
    summary = summarise(gmina, rows, pond_cost, G)
    from drought_causes import clean_json          # NaN -> null: strict JSON (code review P0 #7)
    (OUT / f"options_{gmina}.json").write_text(json.dumps(clean_json({"summary": summary, "parcels": rows}),
                                                          indent=1, ensure_ascii=False, default=float,
                                                          allow_nan=False))
    figure(gmina, rows, summary)
    return summary


def summarise(gmina, rows, pond_cost, G):
    df = pd.DataFrame(rows)
    wt = df.n_points                                      # area-proportional sample weights
    s = {"gmina": gmina, "parcels": len(df), "weather": G.stations, "seasons_left_out_gap_filled_weather": G.dropped,
         "prices_zl_dt": G.price, "pond_stored_water_cost_zl_m3": pond_cost}
    cur = df[df.crop.isin(list(ec.CROPS))]
    for tag in ("best", "best_without_root_crops"):
        g = cur[tag].map(lambda b: b.get("gain_vs_current_zl_ha") if isinstance(b, dict) else np.nan)
        better = cur[tag].map(lambda b: isinstance(b, dict) and b.get("gain_vs_current_zl_ha", 0) >= 200)
        low_better = cur.apply(lambda r: isinstance(r[tag], dict) and
                               r[tag]["margin_at_low_price_zl_ha"] > r["current_margin_at_low_price_zl_ha"], axis=1)
        s[f"crop_change_{tag}"] = {
            "share_of_area_still_better_at_low_prices_%": round(100 * float(np.average(low_better, weights=wt[cur.index])), 0),
            "share_of_area_gaining_200_zl_ha_or_more_%": round(100 * float(np.average(better, weights=wt[cur.index])), 0),
            "median_gain_zl_ha": round(float(g.median())),
            "most_often_best": cur[tag].map(lambda b: b["crop"] if isinstance(b, dict) else None).value_counts().head(4).to_dict()}
    opts = {}
    for name in list(OPTIONS) + ["earlier_sowing_10d"]:
        v = [(r["options"][name], r["n_points"]) for r in rows if name in r.get("options", {})]
        if not v:
            continue
        net = np.array([o["net_zl_ha_yr"] for o, _ in v]); w = np.array([p for _, p in v])
        opts[name] = {"parcels": len(v), "dry_year_water_mm_median": round(float(np.median([o["dry_year_water_mm"] for o, _ in v])), 1),
                      "dry_year_deficit_share_change_pts_median": round(float(np.median([o["dry_year_deficit_share_change_pts"] for o, _ in v])), 1),
                      "water_part_zl_ha_yr_median": round(float(np.median([o["water_part_zl_ha_yr"] for o, _ in v]))),
                      "net_zl_ha_yr_median": round(float(np.median(net))),
                      "net_zl_ha_yr_p10_p90": [round(float(np.percentile(net, 10))), round(float(np.percentile(net, 90)))],
                      "share_of_area_paying_%": round(100 * float(np.average(net > 0, weights=w)), 0),
                      "share_paying_even_with_low_response_%": round(100 * float(np.average(
                          [o["range_zl_ha_yr"][0] > 0 for o, _ in v], weights=w)), 0)}
    s["options"] = opts
    pv = [r["pond"] for r in rows if "pond" in r]
    if pv:
        vals = np.array([p["water_value_zl_per_m3"] for p in pv])
        s["pond"] = {"parcels_needing_water": len(pv), "water_value_zl_m3_median": round(float(np.median(vals)), 2),
                     "water_value_zl_m3_p90": round(float(np.percentile(vals, 90)), 2),
                     "pond_plus_pumping_cost_zl_m3": round(pond_cost["central"] + PUMPING_ZL_M3, 2),
                     "share_where_value_exceeds_pond_plus_pumping_%": round(100 * float((vals > pond_cost["central"] + PUMPING_ZL_M3).mean()), 0),
                     "share_where_value_exceeds_cheap_pond_%": round(100 * float((vals > pond_cost["low"] + PUMPING_ZL_M3).mean()), 0),
                     "share_runoff_fed_pond_possible_%": round(100 * float(np.mean([p["runoff_fed_pond_possible"] for p in pv])), 0)}
    print(json.dumps({k: v for k, v in s.items() if k not in ("prices_zl_dt",)}, indent=1, ensure_ascii=False))
    return s


def figure(gmina, rows, s):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names, data = [], []
    for name in s["options"]:
        names.append(name.replace("_", " "))
        data.append([r["options"][name]["net_zl_ha_yr"] for r in rows if name in r.get("options", {})])
    crop = [r["best_without_root_crops"]["gain_vs_current_zl_ha"] for r in rows
            if isinstance(r.get("best_without_root_crops"), dict) and "gain_vs_current_zl_ha" in r["best_without_root_crops"]]
    fig, ax = plt.subplots(1, 2, figsize=(13, 0.55 * len(names) + 2), gridspec_kw={"width_ratios": [3, 2]})
    for a, nm, dt in ((ax[0], names, data), (ax[1], ["best cereal / rapeseed / maize\nsuited to the soil vs declared"], [crop])):
        a.boxplot(dt, orientation="horizontal", tick_labels=nm, showfliers=False)
        for i, v in enumerate(dt, 1):
            a.scatter(v, np.full(len(v), i) + np.random.default_rng(i).uniform(-0.15, 0.15, len(v)), s=7, alpha=0.45)
        a.axvline(0, color="k", lw=0.7)
        a.set_xlabel("net gain [zł/ha/yr]")
    ax[0].set_title(f"{gmina}: soil, water and sowing options on the declared crop (dots = parcels)", loc="left", fontsize=10)
    ax[1].set_title("crop change (potatoes / sugar beet left out:\nthey need a contract, storage and machinery)", loc="left", fontsize=9)
    fig.tight_layout(); fig.savefig(OUT / f"options_{gmina}.png", dpi=120)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--gmina", default="Pniewy")
    run(ap.parse_args().gmina)
