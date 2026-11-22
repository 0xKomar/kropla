"""Ten-season water history of one crop at one place (FAO-56 single-Kc bucket).

    weather (IMGW synop, inverse-distance weighted) -> ET0 Penman-Monteith (FAO-56 eq. 6)
    -> crop demand ETc = Kc(t) * ET0 -> daily root-zone bucket (TAW from the soil)
    -> actual use ETa, deficit ETc - ETa, stress days (Ks < 1).

ET0 inputs: Tmax/Tmin and sunshine (radiation by Angstrom, a=0.25, b=0.50, FAO-56 eq. 35) from
the daily synop file; daily mean wind and vapour pressure from its s_d_t file. The current
year is published monthly without wind/humidity: FAO-56 fallbacks are used there
(ea = e0(Tmin), eq. 48; u2 = 2 m/s), and Hargreaves (eq. 52) on days without sunshine data.

Water balance: the SAME engine as the cause analysis (dzialki.drought.simulate): two-layer bucket
(top 0-30 cm + subsoil to the rooting depth), soil evaporation only from the top layer outside the
season, snow store, FAO-56 p adjustment. It runs CONTINUOUSLY from the first weather day (about 14
months before the first season) through the analysis date, so a dry autumn or winter carries into
the next season; there is no reset on 1 November. Initial-condition scenarios (20 / 50 / 80 %
depleted at the start) show how much the first seasons still depend on the unknown start.
No irrigation, no runoff, no capillary rise from groundwater.

Crop parameters (Kc curve, rooting depth, p, Ky) and the soil function (texture profile of the
1:5000 soil map -> Rosetta 3 -> TAW over the rooting depth) are shared with dzialki/drought.py.
Each season is also run with the low and high root-zone capacity of the soil band.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from time import perf_counter

import numpy as np
import pandas as pd

from . import drought as dr, imgw
from .model import et0_hargreaves, et0_penman_monteith, extraterrestrial_radiation
from .swapweather import daylength_h, sat_vp_kpa

# ONE crop table for every water balance in the repository: Kc nodes, Kc (ini/mid/end), maximum
# rooting depth, depletion fraction p and FAO-33 Ky come from dzialki/drought.py (calibrated there on
# the IUNG soil-moisture probes and GUS regional yields; code review 2026-11-21, P0 #4/#5). The live
# report keeps its own Polish labels only.
# stages = (start, end of initial, end of development, end of mid-season, harvest).
CROP_GROUP = {"winter_wheat": "winter_cereal", "winter_rye": "winter_cereal",
              "winter_triticale": "winter_cereal", "oats": "spring_cereal", "winter_rapeseed": "winter_rapeseed",
              "spring_barley": "spring_cereal", "maize": "maize", "potato": "potato",
              "sugar_beet": "sugar_beet", "grassland": "grass"}
CROP_LABEL = {"winter_wheat": "pszenica ozima", "winter_rye": "żyto ozime",
              "winter_triticale": "pszenżyto ozime", "oats": "owies", "winter_rapeseed": "rzepak ozimy",
              "spring_barley": "jęczmień jary", "maize": "kukurydza", "potato": "ziemniak",
              "sugar_beet": "burak cukrowy", "grassland": "łąka / pastwisko"}
CROPS: dict[str, dict] = {
    k: {"label": CROP_LABEL[k], "group": g, "stages": tuple(tuple(x) for x in dr.CROPS[g]["nodes"]),
        "kc": tuple(dr.CROPS[g]["kc"]), "zr": dr.CROPS[g]["root_cm"] / 100, "p": dr.CROPS[g]["p"],
        "ky": dr.CROPS[g]["ky"]}
    for k, g in CROP_GROUP.items()
}
KC_OFF = dr.OFFSEASON_KC  # stubble / bare / dormant soil outside the season (same as drought.py)
D0_SHARE = 0.5        # depletion of the bucket on 1 November

# FALLBACK ONLY (no texture on the 1:5000 soil map and no SoilGrids answer): plant-available water
# in 1 m of soil by soil-map complex [mm], a hand-set ASSUMPTION from typical textures. It is not
# correlated with the soil data (r = -0.05 against Rosetta on 137 parcels, code review §1), so the
# report labels it and widens the uncertainty band.
AWC_BY_COMPLEX = {"1": 190, "2": 170, "3": 110, "4": 150, "5": 120, "6": 85, "7": 55,
                  "8": 170, "9": 120, "1z": 170, "2z": 130, "3z": 90}
AWC_DEFAULT = 140.0
# Uncertainty band of the root-zone capacity (low, high multipliers) when it is not derived from the
# mapped texture profile. For the texture profile the band is computed: field capacity at pF 2.2
# instead of pF 2.0 (low) and x1.15 (high), the same LOW/HIGH runs as drought_causes.py.
TAW_BAND = {"soilgrids": (0.8, 1.2), "soil_map_complex": (0.7, 1.3), "default": (0.6, 1.4)}
TAW_HIGH_SCALE = 1.15


def root_zone_capacity(crop: str, awc_mm: float, layers=None, source: str = "default") -> dict:
    """Total available water in the crop's root zone [mm] with a low/high band.

    layers = mapped texture profile [(texture, top_cm, bot_cm)] from the 1:5000 soil map: TAW from
    dzialki/drought.py (Rosetta 3 per texture, pF 2.0 - pF 4.2), i.e. the same soil function as the
    cause analysis. Without a profile awc_mm (per 1 m) is scaled to the rooting depth."""
    root_cm = CROPS[crop]["zr"] * 100
    if layers:
        mid = dr.taw_mm(layers, root_cm)
        lo, hi = dr.taw_mm(layers, root_cm, fc_h=160), mid * TAW_HIGH_SCALE
        how = "soil_map_texture"
    else:
        mid = awc_mm * root_cm / 100
        f_lo, f_hi = TAW_BAND.get(source, TAW_BAND["default"])
        lo, hi = mid * f_lo, mid * f_hi
        how = source
    return {"taw_mm": mid, "taw_low_mm": lo, "taw_high_mm": hi, "root_depth_cm": root_cm, "source": how}


def awc_class(awc_mm: float | None) -> str | None:
    if awc_mm is None:
        return None
    return "high" if awc_mm >= 160 else "medium" if awc_mm >= 100 else "low"


def daily_et0(w: pd.DataFrame, lat: float, alt: float) -> tuple[pd.Series, pd.Series]:
    """ET0 [mm/d] per day and whether wind + humidity were measured that day.

    Since mid-2024 IMGW daily files carry no wind/humidity. FAO-56 fallbacks (ea = e0(Tmin),
    u2 = 2 m/s) bias ET0 upward in dry spells, which would make recent seasons look drier
    than older ones. So fallback days are scaled by the month's ratio measured / fallback
    PM ET0, computed from all days of the record that have both (a local calibration)."""
    doy = w.index.dayofyear.values
    ra_mj = extraterrestrial_radiation(doy, lat) / 0.408
    n_max = daylength_h(doy, lat)
    df = pd.DataFrame(index=w.index)
    df["tmax"] = w.tmax.interpolate(limit=5, limit_direction="both")
    df["tmin"] = w.tmin.interpolate(limit=5, limit_direction="both")
    df["tmean"] = w.tmean.fillna((df.tmax + df.tmin) / 2)
    df["rs_mj"] = (0.25 + 0.50 * np.clip(w.sun_h.values / n_max, 0, 1)) * ra_mj
    measured = w.vp_kpa.notna() & w.wind10.notna()
    fb = df.copy()
    fb["ea_kpa"] = np.minimum(sat_vp_kpa(df.tmin), sat_vp_kpa(df.tmax))
    fb["wind"] = 2.0 / 0.748
    pm_fb = et0_penman_monteith(fb, lat, alt=alt, z_wind=10.0)
    df["ea_kpa"] = np.minimum(w.vp_kpa, sat_vp_kpa(df.tmax))
    df["wind"] = w.wind10.clip(lower=0.3)
    pm_meas = et0_penman_monteith(df, lat, alt=alt, z_wind=10.0)
    both = measured & pm_meas.notna() & pm_fb.notna()
    month = w.index.month
    num = pm_meas[both].groupby(month[both.values]).sum()
    den = pm_fb[both].groupby(month[both.values]).sum()
    ratio = (num / den.where(den > 0)).reindex(range(1, 13)).fillna(1.0).clip(0.6, 1.4)
    pm = pm_meas.where(both, pm_fb * ratio.reindex(month).values)
    hg = et0_hargreaves(df, lat)
    et0 = pm.where(w.sun_h.notna() & pm.notna(), hg)
    return et0.fillna(et0.rolling(7, min_periods=1, center=True).mean()), measured


def kc_daily(index: pd.DatetimeIndex, crop: str) -> pd.Series:
    """Kc for every day: FAO-56 piecewise-linear curve inside each season, KC_OFF outside."""
    c = CROPS[crop]
    ini, mid, end = c["kc"]
    out = np.full(len(index), KC_OFF)
    for y in sorted(set(index.year)):
        xs = [pd.Timestamp(y, m, d) for m, d in c["stages"]]
        sel = (index >= xs[0]) & (index <= xs[-1])
        t = (index[sel] - xs[0]) / pd.Timedelta(days=1)
        out[sel] = np.interp(np.asarray(t, float), [(x - xs[0]) / pd.Timedelta(days=1) for x in xs],
                             [ini, ini, mid, mid, end])
    return pd.Series(out, index=index)


def bucket(precip: np.ndarray, etc: np.ndarray, taw: float, p: float, d0: float,
           adjust_p: bool = True):
    """FAO-56 root-zone depletion Dr per day (eq. 85) with stress coefficient Ks (eq. 84)."""
    raw = p * taw
    dr = d0
    drs, ks_all, eta_all = np.empty(len(precip)), np.empty(len(precip)), np.empty(len(precip))
    for i, (pr, e) in enumerate(zip(precip, etc)):
        if adjust_p:   # FAO-56 Table 22 footnote: p + 0.04 (5 - ETc), as in dzialki/drought.py
            pt = min(max(p + 0.04 * (5 - e), 0.1), 0.8)
            raw = pt * taw
        ks = 1.0 if dr <= raw else max(0.0, (taw - dr) / max(taw - raw, 1e-6))
        eta = ks * e
        dr = min(max(dr - pr + eta, 0.0), taw)
        drs[i], ks_all[i], eta_all[i] = dr, ks, eta
    return drs, ks_all, eta_all


def season_years(crop: str, analysis: date, n: int = 10) -> list[int]:
    m, d = CROPS[crop]["stages"][0]
    last = analysis.year if date(analysis.year, m, d) <= analysis else analysis.year - 1
    return list(range(last - n + 1, last + 1))


def rate(d: float, balance: float, deficits: list[float], balances: list[float],
         partial: bool = False) -> str:
    """Season rating, by the share of its water demand the crop could not get (d = 1 - ETa/ETc)
    compared with the other seasons, with absolute guards so that a humid region does not get
    'dry' years and a dry region does not get ten 'very dry' ones:
      very_dry  d >= 15 % and among the worst 20 % of the ten seasons (or d >= 40 %);
      dry       d >= 10 % and in the worse half of the ten seasons;
      wet       rain - ET0 in the top 30 % of the seasons, d in the better half and < 10 %;
      normal    everything else.
    A season cut at the analysis date is rated on absolute values only (very_dry >= 25 %,
    dry >= 12 %), because a part-season deficit is not comparable with whole seasons."""
    p80, p50 = float(np.percentile(deficits, 80)), float(np.percentile(deficits, 50))
    wet_thr = float(np.percentile(balances, 70))
    if partial:
        if d >= 0.25:
            return "very_dry"
        if d >= 0.12:
            return "dry"
        return "wet" if balance >= wet_thr and d < 0.05 else "normal"
    if d >= 0.40 or (d >= 0.15 and d >= p80):
        return "very_dry"
    if d >= 0.10 and d >= p50:
        return "dry"
    if balance >= wet_thr and d <= p50 and d < 0.10:
        return "wet"
    return "normal"


def _complete_days(valid: pd.Series, start: pd.Timestamp, end: pd.Timestamp) -> bool:
    """A continuous daily bucket needs usable inputs on every calendar day."""
    window = valid.loc[start:end]
    return bool(end >= start and len(window) == (end - start).days + 1 and window.all())


IC_SHARES = (0.5, 0.2, 0.8)   # initial depletion: central, wet, dry start (E2 scenarios)


def _runs(w: pd.DataFrame, et0: pd.Series, valid: pd.Series, crop: str, cap: dict, layers) -> dict:
    """Continuous daily runs of dzialki.drought.simulate: [central, wet start, dry start, low TAW,
    high TAW]. Missing rain counts as 0 and missing ET0 as the 7-day mean (such days are flagged;
    seasons containing them are omitted by the caller)."""
    c = CROPS[crop]
    root = cap["root_depth_cm"]
    top_cm = min(dr.TOP_CM, root)
    taws = np.array([cap["taw_mm"]] * 3 + [cap["taw_low_mm"], cap["taw_high_mm"]])
    if layers:
        t_mid = dr.taw_mm(layers, top_cm)
        tops = np.array([t_mid] * 3 + [dr.taw_mm(layers, top_cm, fc_h=160), t_mid * TAW_HIGH_SCALE])
    else:
        tops = taws * top_cm / root
    d0 = np.array([IC_SHARES[0], IC_SHARES[1], IC_SHARES[2], IC_SHARES[0], IC_SHARES[0]])
    P = w.precip.where(valid, 0.0).fillna(0.0).clip(lower=0).to_numpy(float)
    e0 = et0.where(np.isfinite(et0)).fillna(et0.rolling(7, min_periods=1, center=True).mean()).fillna(1.0)
    kc, season = dr.kc_matrix([c["group"]], w.index)
    M = len(taws)
    tmean = dr.weather_tmean(w)                      # None (no snow store) without temperatures
    if tmean is not None:
        tmean = pd.Series(tmean, index=w.index).interpolate(limit_direction="both").fillna(5.0).to_numpy(float)
    r = dr.simulate(P, e0.to_numpy(float), w.index.year.to_numpy(), np.repeat(kc, M, 0), np.repeat(season, M, 0),
                    taws, np.full(M, c["p"]), None, None, sorted(set(w.index.year)), record=True,
                    taw_top=np.minimum(tops, taws), top_share=np.full(M, float(dr.top_uptake_share(root))),
                    tmean=tmean, d0_share=d0)
    return {"P": P, "e0": e0.to_numpy(float), "tmean": tmean,
            "etc": kc[0] * e0.to_numpy(float), "eta": r["eta_daily"], "ks": r["ks_daily"], "dr": r["dr_daily"],
            "dr_top": r["dr_top_daily"], "swe": r["swe_daily"], "taw": taws, "taw_top": np.minimum(tops, taws),
            "season": season[0]}


# What-if runs reported with the history (used by the money estimates in report_economics.py). They use
# the same engine, soil and continuous weather as the history; "band" repeats the current crop's runs with
# the low / high root-zone capacity of the soil band, so the money ranges include the soil uncertainty.
ORGANIC_MATTER_ADD_MM = 10.0  # catch crops / manure: +10 mm in the top layer (IUNG range 2-15 mm)
SHELTER_ET0_SCALE = 0.95      # tree rows on the windward edges: -5 % ET0 in their lee (parcel_plan.py)
IRRIGATION = {"dose_mm": 25.0, "min_interval_d": 5, "refill_frac": 0.3, "stop_before_end_d": 21,
              "skip_if_rain_mm": 5.0}   # hose reel, as farm_economics.py


def _scenarios(w, P, e0, tmean, valid, crop, awc_mm, layers, awc_source, full_years, limit) -> dict:
    groups = list(dr.CROPS)
    kc_all, season_all = dr.kc_matrix(groups, w.index)
    runs, keys = [], []          # (group index, taw, taw_top, kc scale)

    def cap_of(k, band="mid", soil=None, add=0.0):
        cc = CROPS[k]
        root = cc["zr"] * 100
        top_cm = min(dr.TOP_CM, root)
        if soil is not None:                       # explicit layers (reference soil)
            return dr.taw_mm(soil, root), dr.taw_mm(soil, top_cm)
        cp = root_zone_capacity(k, awc_mm, layers, awc_source)
        taw = {"mid": cp["taw_mm"], "low": cp["taw_low_mm"], "high": cp["taw_high_mm"]}[band]
        if layers:
            top = {"mid": dr.taw_mm(layers, top_cm), "low": dr.taw_mm(layers, top_cm, fc_h=160),
                   "high": dr.taw_mm(layers, top_cm) * TAW_HIGH_SCALE}[band]
        else:
            top = taw * top_cm / root
        return taw + add, min(top + add, taw + add)

    def add_run(key, k, band="mid", soil=None, add=0.0, scale=1.0):
        taw, top = cap_of(k, band, soil, add)
        runs.append((groups.index(CROPS[k]["group"]), taw, top, scale, CROPS[k]["p"], CROPS[k]["zr"] * 100, k))
        keys.append(key)

    for k in CROPS:
        add_run(("crops", k), k)
    for k in {crop, "winter_wheat"}:
        add_run(("reference_soil", k), k, soil=dr.REFERENCE_SOIL)
    for band in ("mid", "low", "high"):
        if band != "mid":
            add_run(("band", band, "crop"), crop, band)
        add_run(("band", band, "organic_matter"), crop, band, add=ORGANIC_MATTER_ADD_MM)
        add_run(("band", band, "shelter"), crop, band, scale=SHELTER_ET0_SCALE)
    irr_keys = [("band", b, "irrigation") for b in ("mid", "low", "high")]

    def simulate(rows, irrigation=None):
        g = np.array([r[0] for r in rows])
        kc = kc_all[g] * np.array([r[3] for r in rows])[:, None]
        return dr.simulate(P, e0, w.index.year.to_numpy(), kc, season_all[g], np.array([r[1] for r in rows]),
                           np.array([r[4] for r in rows]), None, None, full_years,
                           taw_top=np.array([r[2] for r in rows]),
                           top_share=dr.top_uptake_share(np.array([r[5] for r in rows])), tmean=tmean,
                           irrigation=irrigation)

    res = simulate(runs)
    irr_rows = [None] * 3
    for i, b in enumerate(("mid", "low", "high")):
        taw, top = cap_of(crop, b)
        irr_rows[i] = (groups.index(CROPS[crop]["group"]), taw, top, 1.0, CROPS[crop]["p"], CROPS[crop]["zr"] * 100, crop)
    res_irr = simulate(irr_rows, IRRIGATION)

    def table(r, i, k, irrigated=False):
        cc = CROPS[k]
        out = {}
        for j, y in enumerate(full_years):
            start, end = pd.Timestamp(y, *cc["stages"][0]), pd.Timestamp(y, *cc["stages"][-1])
            if end > limit or not _complete_days(valid, pd.Timestamp(y - 1, 11, 1), end):
                continue
            etc_s, eta_s = float(r["etc"][i, j]), float(r["eta"][i, j])
            out[str(y)] = {"x": round(1 - eta_s / etc_s, 4) if etc_s else 0.0, "deficit_mm": round(etc_s - eta_s, 1),
                           **({"irrigation_mm": round(float(r["irr"][i, j]), 1)} if irrigated else {})}
        return out

    sc = {"model": "dzialki.drought two-layer bucket, continuous", "organic_matter_add_mm": ORGANIC_MATTER_ADD_MM,
          "shelter_et0_scale": SHELTER_ET0_SCALE, "reference_soil_layers": [list(x) for x in dr.REFERENCE_SOIL],
          "crops": {}, "reference_soil": {}, "band": {b: {} for b in ("low", "high")}}
    for i, key in enumerate(keys):
        k = runs[i][6]
        t = table(res, i, k)
        if key[0] in ("crops", "reference_soil"):
            sc[key[0]][key[1]] = t
        elif key[1] == "mid":
            sc[key[2]] = t
        else:
            sc["band"][key[1]][key[2]] = t
    for i, b in enumerate(("mid", "low", "high")):
        t = table(res_irr, i, crop, irrigated=True)
        if b == "mid":
            sc["irrigation"] = t
        else:
            sc["band"][b]["irrigation"] = t
    for b in ("low", "high"):
        sc["band"][b].setdefault("crop", sc["crops"][crop])
    return sc


def history(lat: float, lon: float, crop: str, analysis: date,
            awc_mm: float | dict | Callable[[], float | dict], n: int = 10,
            layers=None, awc_source: str = "default") -> dict:
    """awc_mm: plant-available water per 1 m, or the soil_info() dict (awc_mm, soil_layers,
    awc_source), or a callable returning either (the soil query then runs while IMGW loads)."""
    c = CROPS[crop]
    years = season_years(crop, analysis, n)
    started = perf_counter()
    w, used = imgw.weighted_daily(lat, lon, list(range(years[0] - 1, analysis.year + 1)), analysis)
    imgw_daily_s = round(perf_counter() - started, 2)
    w = w.loc[:pd.Timestamp(analysis)].copy() if w is not None else None
    if w is None or w.empty:
        return {
            "status": "unavailable", "reason": "no IMGW data", "crop": crop, "imgw_daily_s": imgw_daily_s,
            "seasons": [], "omitted_season_years": years, "current": None,
        }
    # a continuous run needs every calendar day: missing dates become missing values
    w = w.reindex(pd.date_range(w.index.min(), w.index.max(), freq="D"))
    alt = float(np.mean([u["altitude_m"] for u in used]))
    et0, measured = daily_et0(w, lat, alt)
    measured = measured.reindex(w.index).fillna(False)
    valid = np.isfinite(w.precip) & (w.precip >= 0) & np.isfinite(et0)
    awc_mm = awc_mm() if callable(awc_mm) else awc_mm
    if isinstance(awc_mm, dict):
        layers = awc_mm.get("soil_layers") or layers
        awc_source = awc_mm.get("awc_source", awc_source)
        awc_mm = float(awc_mm["awc_mm"])
    cap = root_zone_capacity(crop, awc_mm, layers, awc_source)
    taw, taw_lo, taw_hi = cap["taw_mm"], cap["taw_low_mm"], cap["taw_high_mm"]
    data_until = w.index.max().date()
    R = _runs(w, et0, valid, crop, cap, layers)
    pos = {d: i for i, d in enumerate(w.index)}
    first_day = w.index.min()

    seasons, raw_rows, omitted_years = [], [], []
    for y in years:
        start = pd.Timestamp(y, *c["stages"][0])
        end = pd.Timestamp(y, *c["stages"][-1])
        spin = pd.Timestamp(y - 1, 11, 1)
        cut = min(end, pd.Timestamp(analysis), pd.Timestamp(data_until))
        if cut < start or spin < first_day or not _complete_days(valid, spin, cut):
            omitted_years.append(y)
            continue
        i0, i1 = pos[start], pos[cut] + 1
        etc_s = float(R["etc"][i0:i1].sum())
        defs = etc_s - R["eta"][:, i0:i1].sum(axis=1)       # per run
        eta_s = etc_s - float(defs[0])
        rain, e0 = float(w.precip.iloc[i0:i1].sum()), float(et0.iloc[i0:i1].sum())
        rel_et = eta_s / etc_s if etc_s else 1.0
        before = valid.loc[spin - pd.Timedelta(days=365):spin - pd.Timedelta(days=1)]
        raw_rows.append({
            "year": y, "partial": bool(cut < end), "start": str(start.date()), "end": str(cut.date()),
            "days": i1 - i0, "expected_days": (end - start).days + 1,
            "rain_mm": round(rain, 1), "et0_mm": round(e0, 1), "balance_mm": round(rain - e0, 1),
            "etc_mm": round(etc_s, 1), "eta_mm": round(eta_s, 1),
            "crop_deficit_mm": round(float(defs[0]), 1), "deficit_share": round(1 - rel_et, 3),
            # soil band: min / max over the central, low- and high-capacity runs (in the oldest season a
            # larger capacity can start with more missing water, so the order is not fixed)
            "crop_deficit_range_mm": [round(float(defs[[0, 3, 4]].min()), 1), round(float(defs[[0, 3, 4]].max()), 1)],
            "initial_condition_range_mm": [round(float(defs[:3].min()), 1), round(float(defs[:3].max()), 1)],
            "stress_days": int((R["ks"][0, i0:i1] < 1).sum()),
            "rel_yield_water": round(max(0.0, 1 - c["ky"] * (1 - rel_et)), 3),
            "soil_water_end_pct": round(100 * (1 - R["dr"][0, i1 - 1] / taw), 0) if taw else None,
            "measured_wind_humidity_pct": round(100 * float(measured.iloc[i0:i1].mean()), 0),
            "state_after_gap": bool(len(before) and not before.all()),
            "_doy_cut": (cut - start).days,
        })
    if not raw_rows:
        return {
            "status": "unavailable", "reason": "insufficient daily weather data", "crop": crop,
            "imgw_daily_s": imgw_daily_s,
            "seasons": [], "omitted_season_years": omitted_years, "current": None,
            "stations": used, "data_until": str(data_until),
        }

    # ratings against the ten-season distribution; a partial season is compared with the
    # other years cut at the same day of the season
    full = [r for r in raw_rows if not r["partial"]] or raw_rows
    deficits = [r["deficit_share"] for r in full]
    for r in raw_rows:
        balances = [x["balance_mm"] for x in full]
        if r["partial"]:
            comp = []
            for y in years:
                s0 = pd.Timestamp(y, *c["stages"][0])
                s1 = s0 + pd.Timedelta(days=r["_doy_cut"])
                if _complete_days(valid, s0, s1):
                    comp.append(float(w.precip.loc[s0:s1].sum() - et0.loc[s0:s1].sum()))
            balances = comp or [r["balance_mm"]]
        r["rating"] = rate(r["deficit_share"], r["balance_mm"], deficits, balances, r["partial"])
        r.pop("_doy_cut")
        seasons.append(r)

    # state at the analysis date, from the same continuous run
    spin = pd.Timestamp(analysis.year - (0 if analysis.month >= 11 else 1), 11, 1)
    a_ts = min(pd.Timestamp(analysis), pd.Timestamp(data_until))
    current = None
    last30_start = a_ts - pd.Timedelta(days=29)
    if (
        spin >= first_day
        and _complete_days(valid, spin, a_ts)
        and _complete_days(valid, last30_start, a_ts)
        and (a_ts - spin).days > 10
    ):
        ia = pos[a_ts]
        last30 = (w.index > a_ts - pd.Timedelta(days=30)) & (w.index <= a_ts)
        clim = []
        for k in range(1, n + 1):
            e_k = a_ts - pd.DateOffset(years=k)
            s_k = e_k - pd.Timedelta(days=29)
            if _complete_days(valid, s_k, e_k):
                clim.append(float(w.precip.loc[s_k:e_k].sum() - et0.loc[s_k:e_k].sum()))
        s0 = pd.Timestamp(analysis.year, *c["stages"][0])
        e0_ = pd.Timestamp(analysis.year, *c["stages"][-1])
        in_season = bool(s0 <= pd.Timestamp(analysis) <= e0_)
        sw = [100 * (1 - R["dr"][k, ia] / R["taw"][k]) for k in (0, 3, 4)]
        current = {
            "date": str(a_ts.date()), "requested_date": str(analysis),
            "in_season": in_season,
            "soil_water_pct": round(100 * (1 - R["dr"][0, ia] / taw), 0) if taw else None,
            "soil_water_range_pct": [round(float(min(sw)), 0), round(float(max(sw)), 0)],
            "topsoil_water_pct": round(100 * (1 - R["dr_top"][0, ia] / R["taw_top"][0]), 0),
            "snow_water_mm": round(float(R["swe"][0, ia]), 1),
            "stress_now": bool(in_season and R["ks"][0, ia] < 1),
            "rain_30d_mm": round(float(w.precip[last30].sum()), 1),
            "et0_30d_mm": round(float(et0[last30].sum()), 1),
            "balance_30d_mm": round(float(w.precip[last30].sum() - et0[last30].sum()), 1),
            "balance_30d_normal_mm": round(float(np.mean(clim)), 1) if clim else None,
            "data_lag_days": (pd.Timestamp(analysis) - a_ts).days,
        }
    full_years = [r["year"] for r in seasons if not r["partial"]]
    scenarios = None
    if full_years:
        try:
            scenarios = _scenarios(w, R["P"], R["e0"], R["tmean"], valid, crop, awc_mm, layers, awc_source,
                                   full_years, min(pd.Timestamp(analysis), pd.Timestamp(data_until)))
        except Exception:  # what-if runs are extras: the history stays valid without them
            scenarios = None

    return {"status": "available", "crop": crop, "crop_label": c["label"], "imgw_daily_s": imgw_daily_s,
            "scenarios": scenarios,
            "season_stages": [f"{d:02d}-{m:02d}" for m, d in c["stages"]],
            "kc": list(c["kc"]), "root_depth_m": c["zr"], "p": c["p"], "model_crop": c["group"],
            "taw_mm": round(taw, 0), "taw_range_mm": [round(taw_lo, 0), round(taw_hi, 0)],
            "taw_top_mm": round(float(R["taw_top"][0]), 0),
            "taw_source": cap["source"], "awc_mm": round(awc_mm, 0),
            "water_balance": "two-layer bucket (0-30 cm + subsoil), continuous from "
                             f"{first_day.date()}, snow store; initial depletion 50 % (20 / 80 % scenarios)",
            "stations": used, "data_until": str(data_until), "et0_method": "FAO-56 Penman-Monteith",
            "seasons": seasons, "omitted_season_years": omitted_years, "current": current}
