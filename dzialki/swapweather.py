"""Daily weather for SWAP from IMGW synop files (FAO-56 rules for missing variables).

IMGW 2025 daily synop zips contain Tmax, Tmin, precipitation and sunshine
duration, but not humidity or wind. Following FAO-56:
  * radiation   Rs = (a + b n/N) Ra          (Angstrom, a=0.25, b=0.50; eq. 35)
  * vapour pr.  ea = e0(Tmin)                (eq. 48, humid/sub-humid climates)
  * wind        u2 = 2 m/s                   (recommended default when missing)
"""
from __future__ import annotations

import io
import math
import zipfile

import numpy as np
import pandas as pd

from . import sources
from .model import extraterrestrial_radiation


def imgw_daily_full(station: int, year: int) -> pd.DataFrame:
    raw = sources.cached_get(f"{sources.IMGW}{year}/{year}_{station}_s.zip", binary=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = [n for n in z.namelist() if n.startswith("s_d_") and "_t_" not in n][0]
        df = pd.read_csv(z.open(name), header=None, encoding="cp1250")
    df = df.iloc[:, [2, 3, 4, 5, 7, 13, 20]]
    df.columns = ["y", "m", "d", "tmax", "tmin", "precip", "sun_h"]
    df.index = pd.to_datetime(dict(year=df.y, month=df.m, day=df.d))
    df["precip"] = df.precip.fillna(0.0)
    return df[["tmax", "tmin", "precip", "sun_h"]]


def daylength_h(doy: np.ndarray, lat: float) -> np.ndarray:
    phi = math.radians(lat)
    delta = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(-np.tan(phi) * np.tan(delta))
    return 24 / np.pi * ws


def sat_vp_kpa(t):
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def weather_for_swap(stations_w: list[tuple[int, float]], years: list[int], lat: float) -> pd.DataFrame:
    """Weighted daily weather from several stations, SWAP units.

    Columns: RAD [kJ/m2/d], TMIN, TMAX [C], HUM [kPa], WIND [m/s], RAIN [mm], ETref [mm] (Hargreaves, info)."""
    frames = []
    for yr in years:
        parts = [(imgw_daily_full(s, yr), w) for s, w in stations_w]
        cols = ["tmax", "tmin", "precip", "sun_h"]
        num = sum(f[cols].fillna(0) * w for f, w in parts)
        den = sum(f[cols].notna() * w for f, w in parts)
        frames.append((num / den.where(den > 0)).interpolate(limit_direction="both"))
    df = pd.concat(frames)
    doy = df.index.dayofyear.values
    ra_mm = extraterrestrial_radiation(doy, lat)          # mm/d evaporation equivalent
    ra_mj = ra_mm / 0.408
    n_max = daylength_h(doy, lat)
    rs_mj = (0.25 + 0.50 * np.clip(df.sun_h.values / n_max, 0, 1)) * ra_mj
    tmean = (df.tmax + df.tmin) / 2
    out = pd.DataFrame({
        "RAD": rs_mj * 1000.0,
        "TMIN": df.tmin.round(1), "TMAX": df.tmax.round(1),
        "HUM": sat_vp_kpa(df.tmin).round(3),
        "WIND": 2.0,
        "RAIN": df.precip.round(1),
        "ETref": (0.0023 * ra_mm * (tmean + 17.8) * np.sqrt((df.tmax - df.tmin).clip(lower=0))).round(2),
    }, index=df.index)
    return out
