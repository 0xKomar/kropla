"""Soil hydraulic parameters (Mualem-van Genuchten) per parcel, per layer, 0-200 cm.

Same recipe as EU-SoilHydroGrids (pedotransfer functions applied to SoilGrids),
but open and immediate:
  * SoilGrids 2.0 (ISRIC, CC-BY 4.0) sand/silt/clay/bulk density/coarse fragments/SOC
    for 6 standard depths, fetched as small GeoTIFF subsets via ISRIC's WCS;
  * Rosetta 3 pedotransfer (Zhang & Schaap 2017; `rosetta-soil` package) ->
    theta_r, theta_s, alpha [1/cm], n, Ks [cm/day]  == SWAP's ORES, OSAT, ALFA, NPAR, KSATFIT.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

from . import sources

RAW = sources.ROOT / "data" / "raw" / "soilgrids"
RAW.mkdir(parents=True, exist_ok=True)

DEPTHS = [("0-5cm", 0, 5), ("5-15cm", 5, 15), ("15-30cm", 15, 30),
          ("30-60cm", 30, 60), ("60-100cm", 60, 100), ("100-200cm", 100, 200)]
# property -> divisor to physical units (SoilGrids 2.0 conventions)
PROPS = {"sand": 10, "silt": 10, "clay": 10,   # g/kg -> %
         "bdod": 100,                          # cg/cm3 -> g/cm3
         "cfvo": 10,                           # cm3/dm3 -> vol %
         "soc": 10}                            # dg/kg -> g/kg

WCS = "https://maps.isric.org/mapserv"


def fetch_layers(bbox_wgs84: tuple[float, float, float, float]) -> dict[tuple[str, str], Path]:
    """Download (cached) GeoTIFF subsets for all properties x depths."""
    minx, miny, maxx, maxy = bbox_wgs84
    tag = f"{minx:.3f}_{miny:.3f}_{maxx:.3f}_{maxy:.3f}"
    out = {}
    for prop in PROPS:
        for d, _, _ in DEPTHS:
            path = RAW / f"{prop}_{d}_{tag}.tif"
            if not path.exists():
                params = {"map": f"/map/{prop}.map", "SERVICE": "WCS", "VERSION": "2.0.1",
                          "REQUEST": "GetCoverage", "COVERAGEID": f"{prop}_{d}_mean",
                          "FORMAT": "image/tiff",
                          "SUBSET": [f"long({minx},{maxx})", f"lat({miny},{maxy})"],
                          "SUBSETTINGCRS": "http://www.opengis.net/def/crs/EPSG/0/4326",
                          "OUTPUTCRS": "http://www.opengis.net/def/crs/EPSG/0/4326"}
                data = sources.cached_get(WCS, params, binary=True, min_interval=0.3)
                if not data[:4] in (b"II*\x00", b"MM\x00*"):
                    raise RuntimeError(f"WCS did not return a GeoTIFF for {prop} {d}: {data[:200]!r}")
                path.write_bytes(data)
            out[(prop, d)] = path
    return out


def sample(layers: dict, lon: np.ndarray, lat: np.ndarray) -> pd.DataFrame:
    """Long table: one row per point x depth with physical units."""
    rows = []
    pts = list(zip(lon, lat))
    for d, top, bot in DEPTHS:
        vals = {}
        for prop, div in PROPS.items():
            with rasterio.open(layers[(prop, d)]) as src:
                v = np.array([x[0] for x in src.sample(pts)], dtype=float)
            v[v <= 0] = np.nan if prop != "cfvo" else 0  # 0 = nodata (urban/water) except coarse frags
            vals[prop] = v / div
        for i in range(len(pts)):
            rows.append({"pt": i, "depth": d, "top_cm": top, "bot_cm": bot,
                         **{p: vals[p][i] for p in PROPS}})
    return pd.DataFrame(rows)


def van_genuchten(tab: pd.DataFrame) -> pd.DataFrame:
    """Add Rosetta-3 MvG parameters, and water contents at field capacity / wilting point."""
    from rosetta import rosetta
    tab = tab.copy()
    ok = tab[["sand", "silt", "clay", "bdod"]].notna().all(axis=1)
    x = tab.loc[ok, ["sand", "silt", "clay", "bdod"]].to_numpy(dtype=float, copy=True)
    # normalise texture to 100 %
    x[:, :3] = x[:, :3] / x[:, :3].sum(axis=1, keepdims=True) * 100
    mean, _std, _codes = rosetta(3, x)  # 'arith' estimate: plain (not log10) values
    tab.loc[ok, "theta_r"] = mean[:, 0]
    tab.loc[ok, "theta_s"] = mean[:, 1]
    tab.loc[ok, "alpha_1_cm"] = mean[:, 2]
    tab.loc[ok, "n"] = mean[:, 3]
    tab.loc[ok, "ks_cm_d"] = mean[:, 4]
    tab.loc[ok, "k0_cm_d"] = mean[:, 5]   # matching-point K, recommended as SWAP KSATFIT
    tab.loc[ok, "l_mualem"] = mean[:, 6]  # Mualem tortuosity L = SWAP LEXP
    # correct for stones: water held only in the fine-earth fraction
    fine = 1 - tab.cfvo.fillna(0) / 100
    for h, name in ((100, "theta_fc_pf2"), (330, "theta_fc_33kpa"), (15000, "theta_wp")):
        tab[name] = theta(h, tab) * fine
    tab["awc_mm"] = (tab.theta_fc_33kpa - tab.theta_wp) * (tab.bot_cm - tab.top_cm) * 10
    return tab


def theta(h_cm, t) -> pd.Series:
    """MvG retention curve: water content at suction h (positive, cm)."""
    m = 1 - 1 / t.n
    return t.theta_r + (t.theta_s - t.theta_r) / (1 + (t.alpha_1_cm * h_cm) ** t.n) ** m


def profiles_for_points(lon, lat, pad=0.01) -> pd.DataFrame:
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    bbox = (lon.min() - pad, lat.min() - pad, lon.max() + pad, lat.max() + pad)
    return van_genuchten(sample(fetch_layers(bbox), lon, lat))
