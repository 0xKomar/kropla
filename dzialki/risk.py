"""Risk zones inside a parcel from the 1 m terrain model: erosion, waterlogging, drying.

All three come from two numbers per cell that a farmer can see in the field:
  * how much land drains through the cell (D8 contributing area `a`, m²),
  * how steep it is (slope β, smoothed over ~5 m so single LiDAR cells do not count).
TWI (topographic wetness index, Beven & Kirkby 1979) = ln(a_s / tan β) with a_s = a / cell width
(specific catchment area, m). High TWI = water collects and the ground stays wet; low TWI =
water leaves fast and the soil dries first.

Thresholds (kept deliberately simple and explainable):
  * erosion - concentrated flow: a >= 0.3 ha on slope >= 3°. Ephemeral gullies on European
    loess cropland start where the contributing area times slope exceeds a critical value
    S >= a·A^-b; with typical cropland coefficients (Poesen et al. 2003; Vandaele et al. 1996)
    this is ~0.1-1 ha at 3-6 % slope, so 0.3 ha / 3° (5 %) marks flow paths that wash out
    rills or gullies in heavy rain. Cells are widened by 2 m to the side (the width of a rill
    band). Sheet/rill erosion on open slopes: slope >= 6° (~10 %), the IUNG class from which
    water erosion on arable land is at least moderate (Józefaciuk & Józefaciuk 1999).
  * waterlogging: closed depressions deeper than 5 cm (water has nowhere to go), plus flat
    (< 2°) cells in the wettest 10 % of the analysis window by TWI.
  * drying: cells in the driest 15 % of the window by TWI that also stand above their
    surroundings (higher than the 25 m neighbourhood mean by > 0.15 m): knolls, ridges and
    upper convex slopes, where rain runs off and the soil holds the least water.
Percentiles are taken over the whole terrain window (parcel + 300 m), so "wettest" and "driest"
are relative to the local landscape, not absolute.
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import binary_dilation, binary_opening, label, uniform_filter

EROSION_AREA_M2 = 3000.0
EROSION_SLOPE_DEG = 3.0
STEEP_SLOPE_DEG = 6.0
WET_DEPTH_M = 0.05
WET_PCT, WET_MAX_SLOPE = 90, 2.0
DRY_PCT, DRY_RELIEF_M = 15, 0.15


def _drop_small(mask: np.ndarray, min_cells: int) -> np.ndarray:
    lab, n = label(mask)
    if n == 0:
        return mask
    sizes = np.bincount(lab.ravel())
    keep = sizes >= min_cells
    keep[0] = False
    return keep[lab]


def twi(area_m2: np.ndarray, slope_deg: np.ndarray, cell: float) -> np.ndarray:
    tanb = np.tan(np.radians(np.maximum(slope_deg, 0.5)))     # flat cells: cap at 0.5°
    return np.log((area_m2 / cell) / tanb)


def zones(grid: dict, to_poly) -> dict:
    """grid: DEM working arrays from parcel_terrain.analyze; to_poly(mask) -> shapely geometry."""
    z, cell, area, pmask = grid["z"], grid["cell"], grid["area_m2"], grid["pmask"]
    slope = np.nan_to_num(grid["slope"])
    s5 = uniform_filter(slope, size=max(3, int(5 / cell)))
    s10 = grid["slope_s"]
    t = uniform_filter(twi(area, s5, cell), size=3)
    valid = ~np.isnan(z)
    t_wet, t_dry = np.percentile(t[valid], WET_PCT), np.percentile(t[valid], DRY_PCT)
    zf = np.where(valid, z, np.nanmean(z))
    relief = zf - uniform_filter(zf, size=max(5, int(25 / cell)))
    n_parcel = max(int(pmask.sum()), 1)
    min_cells = int(20 / cell ** 2)

    gully = (area >= EROSION_AREA_M2) & (s5 >= EROSION_SLOPE_DEG) & ~grid["wc"]
    steep = _drop_small(s10 >= STEEP_SLOPE_DEG, int(100 / cell ** 2))
    erosion = (binary_dilation(gully, iterations=max(1, int(2 / cell))) | steep) & pmask
    wet = (grid["dep"] > WET_DEPTH_M) | ((t >= t_wet) & (s5 < WET_MAX_SLOPE))
    wet = _drop_small(binary_opening(wet & ~grid["wc"]) | (grid["dep"] > WET_DEPTH_M), min_cells) & pmask
    dry = _drop_small(binary_opening((t <= t_dry) & (relief > DRY_RELIEF_M)), min_cells) & pmask

    def pack(mask, extra):
        geom = to_poly(mask) if mask.any() else None
        if geom is not None:
            geom = geom.simplify(0.7 * cell).buffer(0)
        return {"geom": geom, "area_ha": round(float(mask.sum()) * cell * cell / 1e4, 3),
                "share_pct": round(100 * float(mask.sum()) / n_parcel, 1), **extra}

    in_gully = gully & pmask
    return {
        "erosion": pack(erosion, {
            "gully_length_m": round(float(in_gully.sum()) * cell),
            "steep_share_pct": round(100 * float((steep & pmask).sum()) / n_parcel, 1),
            "max_area_on_gully_ha": round(float(area[in_gully].max()) / 1e4, 2) if in_gully.any() else 0.0,
            "thresholds": {"area_m2": EROSION_AREA_M2, "slope_deg": EROSION_SLOPE_DEG,
                           "steep_slope_deg": STEEP_SLOPE_DEG}}),
        "waterlogging": pack(wet, {
            "depression_share_pct": round(100 * float(((grid["dep"] > WET_DEPTH_M) & pmask).sum()) / n_parcel, 1),
            "thresholds": {"depression_depth_m": WET_DEPTH_M, "twi_percentile": WET_PCT,
                           "twi_value": round(float(t_wet), 2), "max_slope_deg": WET_MAX_SLOPE}}),
        "drying": pack(dry, {
            "thresholds": {"twi_percentile": DRY_PCT, "twi_value": round(float(t_dry), 2),
                           "relief_m": DRY_RELIEF_M, "neighbourhood_m": 25}}),
        "twi_parcel": {"mean": round(float(t[pmask].mean()), 2),
                       "p10": round(float(np.percentile(t[pmask], 10)), 2),
                       "p90": round(float(np.percentile(t[pmask], 90)), 2)},
        "slope_parcel_deg": {"mean": round(float(s5[pmask].mean()), 1),
                             "p90": round(float(np.percentile(s5[pmask], 90)), 1),
                             "max": round(float(s5[pmask].max()), 1)},
    }
