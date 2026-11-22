"""Ten-season water history of one crop at one place (FAO-56 single-Kc bucket).

    weather (IMGW synop, inverse-distance weighted) -> ET0 Penman-Monteith (FAO-56 eq. 6)
    -> crop demand ETc = Kc(t) * ET0 -> daily root-zone bucket (TAW from the soil)
    -> actual use ETa, deficit ETc - ETa, stress days (Ks < 1).

ET0 inputs: Tmax/Tmin and sunshine (radiation by Angstrom, a=0.25, b=0.50, FAO-56 eq. 35) from
the daily synop file; daily mean wind and vapour pressure from its s_d_t file. The current
year is published monthly without wind/humidity: FAO-56 fallbacks are used there
(ea = e0(Tmin), eq. 48; u2 = 2 m/s), and Hargreaves (eq. 52) on days without sunshine data.

Bucket: starts on 1 November of the previous year half full (after harvest and autumn
evaporation) and runs through winter with Kc 0.5, so a dry winter carries into spring.
Rain above field capacity drains. No irrigation, no capillary rise from groundwater.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from time import perf_counter

import numpy as np
import pandas as pd

from . import imgw
from .model import et0_hargreaves, et0_penman_monteith, extraterrestrial_radiation
from .swapweather import daylength_h, sat_vp_kpa

# FAO-56 Table 12 (Kc ini / mid / end), Table 22 (root depth, depletion fraction p),
# FAO-33 Ky; growth stages as calendar dates typical for Poland (COBORU / IUNG calendars):
# stages = (start, development, mid-season, late season, harvest).
# Root depth is capped at 1 m because the soil water capacity below is given per 1 m profile.
CROPS: dict[str, dict] = {
    # winter cereals: season counted from spring regrowth, Kc_ini for a closed winter canopy
    "winter_wheat": {"label": "pszenica ozima", "stages": ((3, 1), (4, 10), (5, 15), (6, 25), (7, 20)),
                     "kc": (0.70, 1.15, 0.30), "zr": 1.0, "p": 0.55, "ky": 1.05},
    "winter_rapeseed": {"label": "rzepak ozimy", "stages": ((3, 1), (3, 25), (4, 25), (6, 10), (7, 15)),
                        "kc": (0.60, 1.10, 0.35), "zr": 1.0, "p": 0.60, "ky": 1.00},
    "winter_rye": {"label": "żyto ozime", "stages": ((3, 1), (4, 5), (5, 10), (6, 20), (7, 15)),
                   "kc": (0.70, 1.15, 0.30), "zr": 1.0, "p": 0.55, "ky": 1.05},
    "winter_triticale": {"label": "pszenżyto ozime", "stages": ((3, 1), (4, 10), (5, 15), (6, 25), (7, 20)),
                         "kc": (0.70, 1.15, 0.30), "zr": 1.0, "p": 0.55, "ky": 1.05},
    "spring_barley": {"label": "jęczmień jary", "stages": ((4, 1), (4, 20), (5, 20), (6, 30), (7, 25)),
                      "kc": (0.30, 1.15, 0.25), "zr": 1.0, "p": 0.55, "ky": 1.00},
    "oats": {"label": "owies", "stages": ((4, 1), (4, 20), (5, 25), (7, 5), (7, 31)),
             "kc": (0.30, 1.15, 0.25), "zr": 1.0, "p": 0.55, "ky": 1.00},
    "maize": {"label": "kukurydza", "stages": ((4, 25), (5, 20), (6, 30), (8, 15), (9, 30)),
              "kc": (0.30, 1.20, 0.35), "zr": 1.0, "p": 0.55, "ky": 1.25},
    "potato": {"label": "ziemniak", "stages": ((4, 20), (5, 15), (6, 15), (7, 31), (9, 10)),
               "kc": (0.50, 1.15, 0.75), "zr": 0.6, "p": 0.35, "ky": 1.10},
    "sugar_beet": {"label": "burak cukrowy", "stages": ((4, 5), (5, 15), (6, 30), (8, 31), (10, 15)),
                   "kc": (0.35, 1.20, 0.70), "zr": 0.9, "p": 0.55, "ky": 1.00},
    # meadow / pasture cut 2-3 times a year: FAO-56 'grass hay, averaged cutting effects'
    "grassland": {"label": "łąka / pastwisko", "stages": ((4, 1), (4, 20), (5, 10), (9, 30), (10, 31)),
                  "kc": (0.90, 1.00, 0.85), "zr": 0.6, "p": 0.60, "ky": 1.00},
}
KC_OFF = 0.5          # bare / winter-covered soil outside the season
D0_SHARE = 0.5        # depletion of the bucket on 1 November

# Plant-available water in 1 m of soil by soil-map complex [mm]. ASSUMPTION based on typical
# textures of the complexes (IUNG): loess/heavy soils hold most, sands least.
AWC_BY_COMPLEX = {"1": 190, "2": 170, "3": 110, "4": 150, "5": 120, "6": 85, "7": 55,
                  "8": 170, "9": 120, "1z": 170, "2z": 130, "3z": 90}
AWC_DEFAULT = 140.0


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


def bucket(precip: np.ndarray, etc: np.ndarray, taw: float, p: float, d0: float):
    """FAO-56 root-zone depletion Dr per day (eq. 85) with stress coefficient Ks (eq. 84)."""
    raw = p * taw
    dr = d0
    drs, ks_all, eta_all = np.empty(len(precip)), np.empty(len(precip)), np.empty(len(precip))
    for i, (pr, e) in enumerate(zip(precip, etc)):
        ks = 1.0 if dr <= raw else max(0.0, (taw - dr) / (taw - raw))
        eta = ks * e
        dr = min(max(dr - pr + eta, 0.0), taw)
        drs[i], ks_all[i], eta_all[i] = dr, ks, eta
    return drs, ks_all, eta_all


# What-if runs reported with the history (used by the money estimates in report_economics.py).
REFERENCE_AWC_MM = 170.0      # deep loam (complexes 1-2): the reference soil of the cause split
ORGANIC_MATTER_ADD_MM = 10.0  # catch crops / manure: +10 mm of root-zone storage (IUNG range 2-15 mm)
SHELTER_ET0_SCALE = 0.95      # tree rows on the windward edges: -5 % ET0 in their lee (parcel_plan.py)
IRRIGATION_DOSE_MM = 25.0     # net mm per pass of a hose reel
IRRIGATION_RETURN_DAYS = 5
IRRIGATION_REFILL = 0.3       # stop 30 % of RAW below field capacity, leaving room for rain


def bucket_irrigated(precip: np.ndarray, etc: np.ndarray, taw: float, p: float, d0: float,
                     season: np.ndarray):
    """The FAO-56 bucket with an automatic irrigation rule inside the season: when depletion passes
    RAW, apply up to 25 mm net, at most every 5 days, refilling to 30 % of RAW below field capacity."""
    raw = p * taw
    dr, last = d0, -IRRIGATION_RETURN_DAYS
    eta_all, irr_all = np.empty(len(precip)), np.zeros(len(precip))
    for i, (pr, e) in enumerate(zip(precip, etc)):
        if season[i] and dr > raw and i - last >= IRRIGATION_RETURN_DAYS:
            amount = min(IRRIGATION_DOSE_MM, dr - IRRIGATION_REFILL * raw)
            dr -= amount
            irr_all[i], last = amount, i
        ks = 1.0 if dr <= raw else max(0.0, (taw - dr) / (taw - raw))
        eta = ks * e
        dr = min(max(dr - pr + eta, 0.0), taw)
        eta_all[i] = eta
    return eta_all, irr_all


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


def history(
    lat: float, lon: float, crop: str, analysis: date, awc_mm: float | Callable[[], float], n: int = 10,
) -> dict:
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
    alt = float(np.mean([u["altitude_m"] for u in used]))
    et0, measured = daily_et0(w, lat, alt)
    valid = np.isfinite(w.precip) & (w.precip >= 0) & np.isfinite(et0)
    kc = kc_daily(w.index, crop)
    awc_mm = awc_mm() if callable(awc_mm) else awc_mm
    taw = awc_mm * min(c["zr"], 1.0)
    data_until = w.index.max().date()

    seasons, raw_rows, omitted_years = [], [], []
    for y in years:
        start = pd.Timestamp(y, *c["stages"][0])
        end = pd.Timestamp(y, *c["stages"][-1])
        spin = pd.Timestamp(y - 1, 11, 1)
        cut = min(end, pd.Timestamp(analysis), pd.Timestamp(data_until))
        if cut < start or not _complete_days(valid, spin, cut):
            omitted_years.append(y)
            continue
        sel = (w.index >= spin) & (w.index <= cut)
        idx = w.index[sel]
        d0 = D0_SHARE * taw
        etc = (kc[sel] * et0[sel]).values
        dr, ks, eta = bucket(w.precip[sel].values, etc, taw, c["p"], d0)
        ins = idx >= start
        days = int(ins.sum())
        expected = (end - start).days + 1
        etc_s, eta_s = float(etc[ins].sum()), float(eta[ins].sum())
        rain, e0 = float(w.precip[sel][ins].sum()), float(et0[sel][ins].sum())
        rel_et = eta_s / etc_s if etc_s else 1.0
        raw_rows.append({
            "year": y, "partial": bool(cut < end), "start": str(start.date()), "end": str(cut.date()),
            "days": days, "expected_days": expected,
            "rain_mm": round(rain, 1), "et0_mm": round(e0, 1), "balance_mm": round(rain - e0, 1),
            "etc_mm": round(etc_s, 1), "eta_mm": round(eta_s, 1),
            "crop_deficit_mm": round(etc_s - eta_s, 1), "deficit_share": round(1 - rel_et, 3),
            "stress_days": int((ks[ins] < 1).sum()),
            "rel_yield_water": round(max(0.0, 1 - c["ky"] * (1 - rel_et)), 3),
            "soil_water_end_pct": round(100 * (1 - dr[-1] / taw), 0) if taw else None,
            "measured_wind_humidity_pct": round(100 * float(measured[sel][ins].mean()), 0),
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

    # state at the analysis date: bucket run continuously from 1 Nov before it
    spin = pd.Timestamp(analysis.year - (0 if analysis.month >= 11 else 1), 11, 1)
    a_ts = min(pd.Timestamp(analysis), pd.Timestamp(data_until))
    sel = (w.index >= spin) & (w.index <= a_ts)
    current = None
    last30_start = a_ts - pd.Timedelta(days=29)
    if (
        _complete_days(valid, spin, a_ts)
        and _complete_days(valid, last30_start, a_ts)
        and sel.sum() > 10
    ):
        dr, ks, _ = bucket(w.precip[sel].values, (kc[sel] * et0[sel]).values, taw, c["p"], D0_SHARE * taw)
        last30 = (w.index > a_ts - pd.Timedelta(days=30)) & (w.index <= a_ts)
        clim = []
        for k in range(1, n + 1):
            e_k = a_ts - pd.DateOffset(years=k)
            s_k = e_k - pd.Timedelta(days=29)
            if _complete_days(valid, s_k, e_k):
                clim.append(float(w.precip.loc[s_k:e_k].sum() - et0.loc[s_k:e_k].sum()))
        s0 = pd.Timestamp(analysis.year, *c["stages"][0])
        e0_ = pd.Timestamp(analysis.year, *c["stages"][-1])
        current = {
            "date": str(a_ts.date()), "requested_date": str(analysis),
            "in_season": bool(s0 <= pd.Timestamp(analysis) <= e0_),
            "soil_water_pct": round(100 * (1 - dr[-1] / taw), 0) if taw else None,
            "stress_now": bool(ks[-1] < 1),
            "rain_30d_mm": round(float(w.precip[last30].sum()), 1),
            "et0_30d_mm": round(float(et0[last30].sum()), 1),
            "balance_30d_mm": round(float(w.precip[last30].sum() - et0[last30].sum()), 1),
            "balance_30d_normal_mm": round(float(np.mean(clim)), 1) if clim else None,
            "data_lag_days": (pd.Timestamp(analysis) - a_ts).days,
        }
    full_years = [r["year"] for r in seasons if not r["partial"]]
    limit = min(pd.Timestamp(analysis), pd.Timestamp(data_until))
    kc_cache: dict[str, pd.Series] = {}

    def season_runs(key: str, awc: float, et0_scale: float = 1.0, irrigate: bool = False) -> dict:
        """Whole seasons of crop `key` on a soil holding `awc` mm per metre (keyed by year)."""
        cc = CROPS[key]
        kc_k = kc_cache.setdefault(key, kc_daily(w.index, key))
        taw_k = awc * min(cc["zr"], 1.0)
        out = {}
        for y in full_years:
            start, end = pd.Timestamp(y, *cc["stages"][0]), pd.Timestamp(y, *cc["stages"][-1])
            spin = pd.Timestamp(y - 1, 11, 1)
            if end > limit or not _complete_days(valid, spin, end):
                continue
            sel = (w.index >= spin) & (w.index <= end)
            ins = w.index[sel] >= start
            etc = (kc_k[sel] * et0[sel] * et0_scale).values
            precip = w.precip[sel].values
            if irrigate:
                eta, irr = bucket_irrigated(precip, etc, taw_k, cc["p"], D0_SHARE * taw_k, ins)
            else:
                _, _, eta = bucket(precip, etc, taw_k, cc["p"], D0_SHARE * taw_k)
                irr = np.zeros(len(eta))
            etc_s, eta_s = float(etc[ins].sum()), float(eta[ins].sum())
            out[str(y)] = {"x": round(1 - eta_s / etc_s, 4) if etc_s else 0.0,
                           "deficit_mm": round(etc_s - eta_s, 1),
                           **({"irrigation_mm": round(float(irr[ins].sum()), 1)} if irrigate else {})}
        return out

    scenarios = None
    if full_years:
        try:
            scenarios = {
                "reference_awc_mm": REFERENCE_AWC_MM, "organic_matter_add_mm": ORGANIC_MATTER_ADD_MM,
                "shelter_et0_scale": SHELTER_ET0_SCALE,
                "crops": {k: season_runs(k, awc_mm) for k in CROPS},
                "reference_soil": {k: season_runs(k, REFERENCE_AWC_MM) for k in {crop, "winter_wheat"}},
                "organic_matter": season_runs(crop, awc_mm + ORGANIC_MATTER_ADD_MM / min(c["zr"], 1.0)),
                "shelter": season_runs(crop, awc_mm, et0_scale=SHELTER_ET0_SCALE),
                "irrigation": season_runs(crop, awc_mm, irrigate=True),
            }
        except Exception:  # what-if runs are extras: the history stays valid without them
            scenarios = None

    return {"status": "available", "crop": crop, "crop_label": c["label"], "imgw_daily_s": imgw_daily_s,
            "scenarios": scenarios,
            "season_stages": [f"{d:02d}-{m:02d}" for m, d in c["stages"]],
            "kc": list(c["kc"]), "root_depth_m": c["zr"], "p": c["p"],
            "taw_mm": round(taw, 0), "awc_mm": round(awc_mm, 0),
            "stations": used, "data_until": str(data_until), "et0_method": "FAO-56 Penman-Monteith",
            "seasons": seasons, "omitted_season_years": omitted_years, "current": current}
