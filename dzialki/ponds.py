"""Can a pond at a LiDAR-found site cover a parcel's dry-year water shortfall?

Couples a pond candidate from parcel_terrain.analyze (basin volume/area for a dam height, contributing
catchment) with the drought water balance (dzialki/drought.py) in one daily loop:

  pond:   S(t+1) = S + catchment runoff + rain on pond - evaporation - seepage - irrigation withdrawal
  parcel: the same FAO-56 bucket as drought.py; on in-season days with crop stress (Dr > RAW) the
          parcel is irrigated back to half of RAW, limited by the water in the pond

Catchment runoff uses the drought model's SCS-CN with the catchment's own slope and the parcel's
soil wetness as a proxy for the catchment's. Assumptions with little evidence are explicit
parameters and are varied in the uncertainty band: seepage (by soil category) and the curve number.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import drought as dr

SEEPAGE_MM_D = {1: 15.0, 2: 6.0, 3: 2.0, 4: 1.0}   # unlined farm pond, by SMSR soil category (ASSUMED)
POND_KC = 1.05            # open-water evaporation ~ 1.05 x ET0 (FAO-56 small shallow water bodies)
IRR_EFF = 0.80            # sprinkler application efficiency
MAX_IRR_MM_D = 25.0       # pumping/application limit per day


def run(parcel: dict, pond: dict, weather: pd.DataFrame, years: list[int], *, cn_shift=0.0,
        seep_scale=1.0, irrigate=True) -> dict:
    """parcel: layers, crop_group, slope, wtd_m, area_ha, smsr_category.
    pond: volume_m3, area_m2 (full), catchment_ha, catchment_slope (m/m).
    Returns daily series and per-year sums (season deficit with and without the pond, pond stats)."""
    P = pd.DataFrame([{k: parcel[k] for k in ("layers", "crop_group", "slope", "wtd_m")}])
    idx, kc, season, _ = dr.build_runs(P, weather.index)
    full = idx["mask"].to_numpy() == 2 ** len(dr.FACTORS) - 1
    r = idx[full].iloc[0]
    kc, season = kc[full][0], season[full][0]
    taw, p0 = float(r.taw), float(r.p)
    crp = float(r.crp)
    cn2_parcel = float(r.cn2) if np.isfinite(r.cn2) else 75.0
    # catchment curve number: arable cover (small grain), the parcel's soil group as a proxy, catchment slope
    hg = "ABCD".index(dr.hydro_group(parcel["layers"]))
    cn2_c = float(np.clip(dr.cn_slope(np.array(float(dr.CN2[pond.get("cover", "small_grain")][hg])),
                                      np.array(pond["catchment_slope"]))
                          + cn_shift, 30, 98))
    cn2_p = float(np.clip(cn2_parcel + cn_shift, 30, 98))
    cn1c, cn3c = dr._cn1_cn3(np.array(cn2_c)); cn1p, cn3p = dr._cn1_cn3(np.array(cn2_p))
    V, A_full = float(pond["volume_m3"]), float(pond["area_m2"])
    seep = SEEPAGE_MM_D[parcel["smsr_category"]] * seep_scale
    area_m2 = parcel["area_ha"] * 1e4
    Pm, E0 = weather.precip.to_numpy(float), weather.et0.to_numpy(float)
    T = len(weather)
    out = {k: np.zeros(T) for k in ("S", "inflow", "evap", "seepage", "irr_mm", "deficit", "etc",
                                    "deficit_noirr", "spill", "q_catch_mm", "rain_pond")}
    dr_i, dr_n, S = 0.5 * taw, 0.5 * taw, 0.0          # new pond starts EMPTY (no free initial water)
    for t in range(T):
        rain = Pm[t]
        # --- catchment runoff (SCS-CN, wetness from the parcel bucket without irrigation) ---
        wet = 1 - dr_n / max(taw, 1e-6)
        if rain > 0:
            sc = 25400 / float(cn1c + (cn3c - cn1c) * wet) - 254
            qc = (rain - 0.2 * sc) ** 2 / (rain + 0.8 * sc) if rain > 0.2 * sc else 0.0
        else:
            qc = 0.0
        # --- pond ---
        S = min(max(S, 0.0), V)                           # rounding can leave -1e-13: never negative
        A = A_full * (S / V) ** (2 / 3) if V > 0 else 0.0
        inflow = qc / 1000 * pond["catchment_ha"] * 1e4
        rain_p = rain / 1000 * A
        evap = min(POND_KC * E0[t] / 1000 * A, S)
        sp = max(min(seep / 1000 * A, S - evap), 0.0)
        S = S + inflow + rain_p - evap - sp
        spill = max(S - V, 0.0); S = min(S, V)
        # --- parcel buckets: with and without irrigation (same physics as drought.simulate) ---
        etc = kc[t] * E0[t]
        pt = float(np.clip(p0 + 0.04 * (5 - etc), 0.1, 0.8)); raw = pt * taw
        res = []
        for d_ in (dr_i, dr_n):
            ks = 1.0 if d_ <= raw else float(np.clip((taw - d_) / max((1 - pt) * taw, 1e-6), 0, 1))
            if rain > 0:
                wv = 1 - d_ / max(taw, 1e-6)
                sp_ = 25400 / float(cn1p + (cn3p - cn1p) * wv) - 254
                q = (rain - 0.2 * sp_) ** 2 / (rain + 0.8 * sp_) if rain > 0.2 * sp_ else 0.0
            else:
                q = 0.0
            cr = crp * d_ / max(taw, 1e-6)
            res.append((ks, ks * etc, q, cr))
        (ks_i, eta_i, q_i, cr_i), (ks_n, eta_n, q_n, cr_n) = res
        irr = 0.0
        if irrigate and season[t] and dr_i > raw:
            want = min(dr_i - 0.5 * raw, MAX_IRR_MM_D)
            avail = S * IRR_EFF / area_m2 * 1000          # mm deliverable from the pond
            irr = max(min(want, avail), 0.0)
            S = max(S - irr / 1000 * area_m2 / IRR_EFF, 0.0)
        dr_i = float(np.clip(dr_i - (rain - q_i) - irr - cr_i + eta_i, 0, taw))
        dr_n = float(np.clip(dr_n - (rain - q_n) - cr_n + eta_n, 0, taw))
        on = season[t]
        out["S"][t], out["inflow"][t], out["evap"][t], out["seepage"][t] = S, inflow, evap, sp
        out["irr_mm"][t], out["spill"][t], out["q_catch_mm"][t], out["rain_pond"][t] = irr, spill, qc, rain_p
        out["deficit"][t] = (etc - eta_i) * on
        out["deficit_noirr"][t] = (etc - eta_n) * on
        out["etc"][t] = etc * on
    daily = pd.DataFrame(out, index=weather.index)
    assert daily.notna().all().all(), "pond balance produced NaN"
    yr = daily.groupby(daily.index.year).sum()
    yr["rain_mm"] = weather.precip.groupby(weather.index.year).sum()
    yr["et0_mm"] = weather.et0.groupby(weather.index.year).sum()
    yr["S_1jun_m3"] = daily.S[(daily.index.month == 6) & (daily.index.day == 1)].groupby(
        daily.index[(daily.index.month == 6) & (daily.index.day == 1)].year).first()
    yr["empty_by_aug"] = daily.S[daily.index.month == 8].groupby(daily.index[daily.index.month == 8].year).min() < 0.05 * V
    yr = yr.loc[years]
    return {"daily": daily, "years": yr, "cn2_catchment": cn2_c, "seepage_mm_d": seep}
