"""Crop water balance and yield model (FAO-56 / FAO-33 simplified).

Per parcel:  ET0 (Hargreaves, from station Tmax/Tmin) -> crop demand ETc = Kc*ET0
             daily root-zone bucket with TAW = soil available water (AWC)
             -> actual crop water use ETa, water deficit ETc-ETa
             -> relative yield  1 - Ya/Ym = Ky (1 - ETa/ETc)
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

# Winter wheat growth stages (day-of-year) and crop coefficients, FAO-56 Table 12
# adapted to central/southern Poland (regrowth ~1 Mar, harvest ~20 Jul).
SEASON = {"start": (3, 1), "dev": (4, 10), "mid": (5, 15), "late": (6, 25), "end": (7, 20)}
KC_INI, KC_MID, KC_END = 0.7, 1.15, 0.4
P_DEPLETION = 0.55   # fraction of TAW usable without stress (FAO-56, wheat)
KY_WHEAT = 1.05      # FAO-33 yield response factor, whole season

# Relative attainable wheat yield by agricultural suitability complex of the
# 1:5000 soil map (1 = wheat very good ... 9 = cereal-fodder weak).
# ASSUMPTION - tune to IUNG valuation tables / local experience.
KOMPLEKS_FACTOR = {"1": 1.00, "2": 0.95, "3": 0.80, "4": 0.80, "5": 0.68,
                   "6": 0.52, "7": 0.40, "8": 0.72, "9": 0.50}
KOMPLEKS_NAME = {"1": "pszenny bardzo dobry", "2": "pszenny dobry", "3": "pszenny wadliwy",
                 "4": "żytni bardzo dobry", "5": "żytni dobry", "6": "żytni słaby",
                 "7": "żytni bardzo słaby", "8": "zbożowo-pastewny mocny",
                 "9": "zbożowo-pastewny słaby", "1z": "użytki zielone bardzo dobre i dobre",
                 "2z": "użytki zielone średnie", "3z": "użytki zielone słabe"}


def extraterrestrial_radiation(doy: np.ndarray, lat_deg: float) -> np.ndarray:
    """Ra in mm/day of evaporation equivalent (FAO-56 eq. 21, x0.408)."""
    phi = math.radians(lat_deg)
    dr = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
    delta = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(-np.tan(phi) * np.tan(delta))
    ra = (24 * 60 / np.pi) * 0.0820 * dr * (ws * np.sin(phi) * np.sin(delta)
                                            + np.cos(phi) * np.cos(delta) * np.sin(ws))
    return 0.408 * ra


def et0_hargreaves(df: pd.DataFrame, lat: float) -> pd.Series:
    ra = extraterrestrial_radiation(df.index.dayofyear.values, lat)
    tr = (df.tmax - df.tmin).clip(lower=0)
    return pd.Series(0.0023 * ra * (df.tmean + 17.8) * np.sqrt(tr), index=df.index).clip(lower=0)


def kc_series(index: pd.DatetimeIndex) -> pd.Series:
    y = index[0].year
    d = {k: pd.Timestamp(y, *v) for k, v in SEASON.items()}
    xs = [d["start"], d["dev"], d["mid"], d["late"], d["end"]]
    ys = [KC_INI, KC_INI, KC_MID, KC_MID, KC_END]
    # compare in days since season start: independent of pandas datetime resolution
    # (pandas 3 defaults to microseconds; raw int64 vs Timestamp.value broke this once)
    t = (index - xs[0]) / pd.Timedelta(days=1)
    return pd.Series(np.interp(np.asarray(t, float), [(x - xs[0]) / pd.Timedelta(days=1) for x in xs], ys),
                     index=index)


def _esat(t):
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def et0_penman_monteith(df: pd.DataFrame, lat: float, alt: float = 250.0,
                        z_wind: float = 10.0) -> pd.Series:
    """FAO-56 Penman-Monteith grass reference ET0 [mm/d] (eq. 6).

    Needs tmax, tmin [C], rs_mj (solar radiation, MJ/m2/d), ea_kpa (actual vapour
    pressure), wind (m/s at z_wind m)."""
    tmean = (df.tmax + df.tmin) / 2
    es = (_esat(df.tmax) + _esat(df.tmin)) / 2
    ea = np.minimum(df.ea_kpa, es)
    delta = 4098 * _esat(tmean) / (tmean + 237.3) ** 2
    gamma = 0.000665 * 101.3 * ((293 - 0.0065 * alt) / 293) ** 5.26
    u2 = df.wind * 4.87 / np.log(67.8 * z_wind - 5.42)
    ra = extraterrestrial_radiation(df.index.dayofyear.values, lat) / 0.408   # MJ/m2/d
    rso = (0.75 + 2e-5 * alt) * ra
    rns = 0.77 * df.rs_mj
    rnl = (4.903e-9 * (((df.tmax + 273.16) ** 4 + (df.tmin + 273.16) ** 4) / 2)
           * (0.34 - 0.14 * np.sqrt(ea)) * (1.35 * np.clip(df.rs_mj / rso, 0.25, 1.0) - 0.35))
    rn = rns - rnl
    et0 = (0.408 * delta * rn + gamma * 900 / (tmean + 273) * u2 * (es - ea)) / (delta + gamma * (1 + 0.34 * u2))
    return et0.clip(lower=0)


def season_weather(weather: pd.DataFrame, year: int, lat: float, method: str = "pm") -> pd.DataFrame:
    """Season slice with ET0 ('pm' = Penman-Monteith if inputs present, else Hargreaves)."""
    s = pd.Timestamp(year, *SEASON["start"]); e = pd.Timestamp(year, *SEASON["end"])
    w = weather.loc[s:e].copy()
    has_pm = {"rs_mj", "ea_kpa", "wind"} <= set(w.columns)
    w["et0"] = et0_penman_monteith(w, lat) if method == "pm" and has_pm else et0_hargreaves(w, lat)
    w.attrs["et0_method"] = "penman-monteith" if method == "pm" and has_pm else "hargreaves"
    w["kc"] = kc_series(w.index)
    w["etc"] = w.kc * w.et0
    return w


def water_balance(w: pd.DataFrame, taw_mm: float) -> dict:
    """Daily root-zone depletion bucket. Starts at field capacity on 1 March
    (winter recharge). Rain above the bucket's capacity drains/runs off."""
    raw = P_DEPLETION * taw_mm
    dr = 0.0
    eta_sum = etc_sum = stress_days = 0.0
    for p, etc in zip(w.precip.values, w.etc.values):
        ks = 1.0 if dr <= raw else max(0.0, (taw_mm - dr) / (taw_mm - raw))
        eta = ks * etc
        dr = min(max(dr - p + eta, 0.0), taw_mm)
        eta_sum += eta; etc_sum += etc; stress_days += ks < 1
    rel_et = eta_sum / etc_sum if etc_sum else 1.0
    return {"etc_mm": etc_sum, "eta_mm": eta_sum, "deficit_mm": etc_sum - eta_sum,
            "stress_days": int(stress_days), "rel_et": rel_et,
            "rel_yield_water": max(0.0, 1 - KY_WHEAT * (1 - rel_et))}
