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
    df = df.iloc[:, [2, 3, 4, 5, 7, 13, 16, 20, 21]]
    df.columns = ["y", "m", "d", "tmax", "tmin", "precip", "snow_cm", "sun_h", "w_sun"]
    # IMGW status '9' = phenomenon did not occur -> 0 h of sunshine (not missing!)
    df.loc[df.sun_h.isna() & (pd.to_numeric(df.w_sun, errors="coerce") == 9), "sun_h"] = 0.0
    df.index = pd.to_datetime(dict(year=df.y, month=df.m, day=df.d))
    df["precip"] = df.precip.fillna(0.0)
    df["snow_cm"] = pd.to_numeric(df.snow_cm, errors="coerce").fillna(0.0)
    return df[["tmax", "tmin", "precip", "snow_cm", "sun_h"]]


HOURLY = ("https://danepubliczne.imgw.pl/data/dane_pomiarowo_obserwacyjne/"
          "dane_meteorologiczne/terminowe/synop/")


def imgw_hourly_daily_means(station: int, year: int) -> pd.DataFrame:
    """Measured daily means from IMGW hourly synop: wind speed at 10 m [m/s],
    vapour pressure [kPa], relative humidity [%]."""
    raw = sources.cached_get(f"{HOURLY}{year}/{year}_{station}_s.zip", binary=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = [n for n in z.namelist() if n.startswith("s_t_")][0]
        df = pd.read_csv(z.open(name), header=None, encoding="cp1250",
                         usecols=[2, 3, 4, 25, 35, 37], low_memory=False)
    df.columns = ["y", "m", "d", "wind10", "vp_hpa", "rh"]
    for c in ("wind10", "vp_hpa", "rh"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df.index = pd.to_datetime(dict(year=df.y, month=df.m, day=df.d))
    g = df.groupby(level=0)
    out = pd.DataFrame({"wind10": g.wind10.mean(), "vp_kpa": g.vp_hpa.mean() / 10, "rh": g.rh.mean(),
                        "n_obs": g.wind10.count()})
    return out[out.n_obs >= 16]        # need most of the 24 hourly readings


def daylength_h(doy: np.ndarray, lat: float) -> np.ndarray:
    phi = math.radians(lat)
    delta = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(-np.tan(phi) * np.tan(delta))
    return 24 / np.pi * ws


def sat_vp_kpa(t):
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def _weighted(parts, cols):
    num = sum(f.reindex(columns=cols).fillna(0) * w for f, w in parts)
    den = sum(f.reindex(columns=cols).notna() * w for f, w in parts)
    return num / den.where(den > 0)


def weather_for_swap(stations_w: list[tuple[int, float]], years: list[int], lat: float,
                     measured: bool = True) -> pd.DataFrame:
    """Weighted daily weather from several stations, SWAP units.

    Columns: RAD [kJ/m2/d], TMIN, TMAX [C], HUM [kPa], WIND [m/s at 10 m], RAIN [mm],
    ETref [mm] (Hargreaves, info), plus SRC_HUM / SRC_WIND = 'measured' or 'FAO56'.
    measured=True uses IMGW hourly vapour pressure and wind; gaps fall back to FAO-56."""
    frames, hourly = [], []
    for yr in years:
        parts = []
        for s, w in stations_w:                 # skip stations without a file for this year
            try:
                parts.append((imgw_daily_full(s, yr), w))
            except Exception as e:
                print(f"  ! daily IMGW {s} {yr}: {str(e)[:80]}")
        if not parts:
            raise RuntimeError(f"no IMGW daily data for {yr} at stations {[s for s, _ in stations_w]}")
        frames.append(_weighted(parts, ["tmax", "tmin", "precip", "sun_h"]))
        if measured:
            hp = []
            for s, w in stations_w:
                try:
                    hp.append((imgw_hourly_daily_means(s, yr), w))
                except Exception as e:  # station/year missing
                    print(f"  ! hourly IMGW {s} {yr}: {e}")
            if hp:
                hourly.append(_weighted(hp, ["wind10", "vp_kpa"]))
    df = pd.concat(frames)
    # SWAP needs every calendar day: fill rows missing from the station files
    df = df.reindex(pd.date_range(df.index.min(), df.index.max(), freq="D"))
    missing = (df.tmax.isna() | df.precip.isna()).to_numpy()
    # temperatures / sunshine are interpolated across gaps; RAIN is not (an interpolated rain gap
    # invents or removes storms): a missing rain day counts as 0 and is flagged in SRC_MET
    rain = df.precip.fillna(0.0)
    df = df.interpolate(limit_direction="both")
    df["precip"] = rain
    hr = pd.concat(hourly).reindex(df.index) if hourly else pd.DataFrame(index=df.index,
                                                                          columns=["wind10", "vp_kpa"])
    doy = df.index.dayofyear.values
    ra_mm = extraterrestrial_radiation(doy, lat)          # mm/d evaporation equivalent
    ra_mj = ra_mm / 0.408
    n_max = daylength_h(doy, lat)
    rs_mj = (0.25 + 0.50 * np.clip(df.sun_h.values / n_max, 0, 1)) * ra_mj
    tmean = (df.tmax + df.tmin) / 2
    # FAO-56 fallbacks: ea = e0(Tmin); u2 = 2 m/s -> 10 m equivalent = 2 / 0.748
    hum_est, wind10_est = sat_vp_kpa(df.tmin), 2.0 / 0.748
    hum = hr.vp_kpa.astype(float).where(hr.vp_kpa.notna(), hum_est)
    # physical cap: actual vapour pressure cannot exceed saturation at Tmax
    hum = np.minimum(hum, sat_vp_kpa(df.tmax))
    wind = hr.wind10.astype(float).where(hr.wind10.notna(), wind10_est).clip(lower=0.3)
    out = pd.DataFrame({
        "RAD": rs_mj * 1000.0,
        "TMIN": df.tmin.round(1), "TMAX": df.tmax.round(1),
        "HUM": hum.round(3),
        "WIND": wind.round(2),
        "RAIN": df.precip.round(1),
        "ETref": (0.0023 * ra_mm * (tmean + 17.8) * np.sqrt((df.tmax - df.tmin).clip(lower=0))).round(2),
        "SRC_HUM": np.where(hr.vp_kpa.notna(), "measured", "FAO56"),
        "SRC_WIND": np.where(hr.wind10.notna(), "measured", "FAO56"),
        "SRC_MET": np.where(missing, "filled", "measured"),   # temperature / rain interpolated across a gap
    }, index=df.index)
    return out
