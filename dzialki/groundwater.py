"""Groundwater (water-table) depth for Polish sites from open sources.

1. Modelled, full coverage: Fan et al. (2013, Science; updated 2017, PNAS) equilibrium
   water-table depth, ~1 km (0.0083°), annual mean. Served by the authors' THREDDS
   (Univ. Santiago de Compostela). We fetch the Poland window once via OPeNDAP.
   Cite: Fan, Miguez-Macho, Jobbágy, Jackson, Otero-Casal (2017) PNAS 114:10572.
2. Measured, sparse: PIG-PIB groundwater monitoring network (MWP), ArcGIS REST
   (hydrogeologia/mwp): static water level and latest measured depth per well.
"""
from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd
import requests

from . import sources

RAW = sources.ROOT / "data" / "raw" / "wtd"
RAW.mkdir(parents=True, exist_ok=True)
DAP = "http://thredds-gfnl.usc.es/thredds/dodsC/GLOBALWTDFTP/annualmeans/EURASIA_WTD_annualmean.nc"
SCALE, OFFSET = 0.015259021896696421, -499.99237048905167
PL = (48.9, 55.0, 14.0, 24.2)          # lat0, lat1, lon0, lon1
MWP = "https://cbdgmapa.pgi.gov.pl/arcgis/rest/services/hydrogeologia/mwp/MapServer/0/query"


def _axis(name):
    t = requests.get(f"{DAP}.ascii?{name}", timeout=120).text
    body = t.split("-" * 45, 1)[-1].split("\n", 2)[-1]
    return np.array(re.findall(r"-?\d+\.\d+(?:[eE][-+]?\d+)?", body), float)


def poland_wtd():
    """(wtd_m [lat, lon] positive = depth below surface, lat, lon). Cached as .npz."""
    f = RAW / "poland_wtd.npz"
    if f.exists():
        z = np.load(f)
        return z["wtd"], z["lat"], z["lon"]
    lat, lon = _axis("lat"), _axis("lon")
    i = np.where((lat >= PL[0]) & (lat <= PL[1]))[0]
    j = np.where((lon >= PL[2]) & (lon <= PL[3]))[0]
    rows = []
    step = 60
    for r0 in range(i.min(), i.max() + 1, step):
        r1 = min(r0 + step - 1, i.max())
        txt = requests.get(f"{DAP}.ascii?WTD[0][{r0}:{r1}][{j.min()}:{j.max()}]", timeout=300).text
        block = txt.split("-" * 28, 1)[-1]
        for line in block.splitlines():
            m = re.match(r"\[0\]\[\d+\], (.*)", line)
            if m:
                rows.append(np.array(m.group(1).split(", "), dtype=np.int32))
    raw = np.vstack(rows).astype(float)
    wtd = -(raw * SCALE + OFFSET)                      # stored negative below surface -> positive depth
    wtd[raw <= -32768] = np.nan
    wtd = np.clip(wtd, 0, None)
    np.savez_compressed(f, wtd=wtd.astype(np.float32), lat=lat[i], lon=lon[j])
    return wtd, lat[i], lon[j]


def wtd_at(lons, lats, radius_cells=0, stat="median"):
    """Modelled water-table depth [m] at points (nearest cell, or median of a window)."""
    wtd, lat, lon = poland_wtd()
    out = []
    for lo, la in zip(np.atleast_1d(lons), np.atleast_1d(lats)):
        ii, jj = int(np.argmin(abs(lat - la))), int(np.argmin(abs(lon - lo)))
        win = wtd[max(ii - radius_cells, 0):ii + radius_cells + 1, max(jj - radius_cells, 0):jj + radius_cells + 1]
        out.append(float(np.nanmedian(win) if stat == "median" else np.nanmin(win)))
    return np.array(out)


def mwp_wells() -> pd.DataFrame:
    """All PIG-PIB monitoring wells with a water-level value (EPSG:2180 coords)."""
    f = RAW / "mwp_wells.json"
    if f.exists():
        return pd.DataFrame(json.loads(f.read_text()))
    feats, off = [], 0
    fields = ("ID,MIEJSCOWOSC,WOJEWODZTWO,WSP_X_1992,WSP_Y_1992,RZEDNA_TERENU,GLEBOKOSC_OTWORU,"
              "ZWIERCIADLO_SWOBODNE,GLEBOKOSC_ZWIERCIADLA,DATA_POMIARU,CHARAKTER_PUNKTU,TYP_OSRODKA,"
              "GLEBOKOSC_W_OD,LITOLOGIA,AKTUALNIE_OBSERWOWANY")
    while True:
        js = requests.get(MWP, params={"where": "GLEBOKOSC_ZWIERCIADLA IS NOT NULL OR ZWIERCIADLO_SWOBODNE IS NOT NULL",
                                       "outFields": fields, "returnGeometry": "false", "f": "json",
                                       "resultOffset": off, "resultRecordCount": 1000}, timeout=120).json()
        batch = [x["attributes"] for x in js.get("features", [])]
        feats += batch
        if len(batch) < 1000:
            break
        off += 1000
    f.write_text(json.dumps(feats, ensure_ascii=False))
    return pd.DataFrame(feats)


# ---------------------------------------------------------------------------------------------
# Head-based depth: water-table ELEVATION model + LiDAR ground height (see gw_heads.py)
# head = a + b*z_NMT + c*(z_NMT - Fan depth) + IDW(neighbour well residuals, k=8, <=60 km)
# depth = z_NMT - head.  LOO on 812 PIG-PIB wells: median |err| 2.1 m (Fan alone 3.9 m).
# ---------------------------------------------------------------------------------------------
_HEAD_MODEL = {}


def _head_model():
    if _HEAD_MODEL:
        return _HEAD_MODEL
    from scipy.spatial import cKDTree
    u = pd.read_csv(sources.ROOT / "data" / "groundwater" / "wells_heads_loo.csv")
    X = np.c_[np.ones(len(u)), u.z_nmt, u.fan_head]
    beta, *_ = np.linalg.lstsq(X, u["head"], rcond=None)
    _HEAD_MODEL.update(beta=beta, res=(u["head"] - X @ beta).to_numpy(), xy=u[["e", "n"]].to_numpy(),
                       tree=cKDTree(u[["e", "n"]].to_numpy()))
    return _HEAD_MODEL


def wtd_head_model(e, n, k=8, p=2.0, max_km=60, z=None):
    """Water-table depth [m] at EPSG:2180 points from the head model. Ground height z (PL-EVRF2007)
    from the GUGiK point service, or passed in (e.g. sampled from an already loaded LiDAR grid).
    Note: the wells behind the model mostly tap the main (first major) aquifer; perched shallow
    water above till is not represented (Brody: 1.7 m measured vs 10.7 m modelled)."""
    from pyproj import Transformer
    e, n = np.atleast_1d(np.asarray(e, float)), np.atleast_1d(np.asarray(n, float))
    m = _head_model()
    if z is None:
        import gw_heads  # nmt_heights lives there
        z = gw_heads.nmt_heights(e, n)
    z = np.atleast_1d(np.asarray(z, float))
    lon, lat = Transformer.from_crs(2180, 4326, always_xy=True).transform(e, n)
    fan_head = z - wtd_at(lon, lat)
    head = m["beta"][0] + m["beta"][1] * z + m["beta"][2] * fan_head
    d, j = m["tree"].query(np.c_[e, n], k=k)
    w = np.where(d < max_km * 1000, 1 / np.maximum(d, 50) ** p, 0)
    head = head + (w * m["res"][j]).sum(1) / np.maximum(w.sum(1), 1e-12)
    return np.clip(z - head, 0, None)


# ---------------------------------------------------------------------------------------------
# Smoothed water table for LOCAL maps. The head model is fitted on wells kilometres apart and gives
# dHead/dz ~ 0.99, i.e. "terrain minus a constant": fine between distant wells, but locally the
# water table is much smoother than the hills (typical unconfined gradients ~1-10 m/km). The head is
# therefore smoothed with a Gaussian of GW_SMOOTH_M. The scale is CHOSEN from typical gradients, not
# fitted: the monitoring wells (mostly in valleys/flat ground) cannot discriminate it (adding a
# smoothed-terrain covariate changed the leave-one-out error 2.12 -> 2.11 m).
# ---------------------------------------------------------------------------------------------
GW_SMOOTH_M = 500.0


def smoothed_water_table(bounds, sigma_m: float = GW_SMOOTH_M, step: float = 20.0, margin: float = 1500.0):
    """Head [m a.s.l.] on a `step` grid around bounds (EPSG:2180), smoothed with a Gaussian of
    sigma_m; the margin keeps the smoothing away from the window edge.
    Returns X, Y (cell centres), ground z, smoothed head Hs, depth = z - Hs (all [ny, nx])."""
    from scipy.ndimage import gaussian_filter
    from . import terrain
    z, x0, ytop, cell, _ = terrain.load_dem(bounds, margin)
    k = max(int(round(step / cell)), 1)
    zc = z[::k, ::k]
    ny, nx = zc.shape
    X, Y = np.meshgrid(x0 + (np.arange(nx) * k + 0.5) * cell, ytop - (np.arange(ny) * k + 0.5) * cell)
    H = np.full(zc.shape, np.nan)
    ok = np.isfinite(zc)
    H[ok] = zc[ok] - wtd_head_model(X[ok], Y[ok], z=zc[ok])
    # normalised convolution so NaN gaps and edges do not bias the smoothed surface
    s = sigma_m / (k * cell)
    w = gaussian_filter(ok.astype(float), s)
    Hs = gaussian_filter(np.where(ok, H, 0.0), s) / np.maximum(w, 1e-6)
    # the water table cannot stand above the ground: where the smoothed surface would, groundwater
    # discharges (springs, wet valley floors) -> cap at ground level, depth 0
    Hs = np.where(ok, np.minimum(Hs, zc), Hs)
    return X, Y, zc, Hs, zc - Hs


# ---------------------------------------------------------------------------------------------
# LOCAL uncertainty of the head model (code review 2.7). The national leave-one-out median |error|
# (2.1 m) is a median over Poland, not a per-parcel interval: errors are spatially clustered and the
# tail is long (Brody, a shallow perched table: 9 m). The local error at a point is the inverse-
# distance-weighted RMS of the EXACT leave-one-out errors of the same neighbour wells the model
# uses (gw_heads.loo_head, column pred_H_z_fan), so it is large where the model fails on nearby
# wells and falls back to the national spread where there are none.
# ---------------------------------------------------------------------------------------------
_UNC = {}
NO_WELL_KM = 20.0        # no monitoring well this close: the local error cannot be checked
LARGE_ERR_M = 5.0


def _loo_errors():
    if _UNC:
        return _UNC
    from scipy.spatial import cKDTree
    u = pd.read_csv(sources.ROOT / "data" / "groundwater" / "wells_heads_loo.csv")
    u = u[np.isfinite(u.obs) & np.isfinite(u.pred_H_z_fan)]
    err = (u.pred_H_z_fan - u.obs).to_numpy(float)
    xy = u[["e", "n"]].to_numpy(float)
    _UNC.update(err=err, obs=u.obs.to_numpy(float), xy=xy, tree=cKDTree(xy),
                global_err=float(np.median(np.abs(err))))
    return _UNC


def wtd_uncertainty(e, n, k=8, p=2.0, max_km=60, exclude_self=False) -> dict:
    """Local error [m] of wtd_head_model at EPSG:2180 points, distance to the nearest well [km] and a
    flag: "no_wells_nearby" (nearest well > NO_WELL_KM), "large_local_error" (> LARGE_ERR_M), "ok".
    exclude_self=True drops a well at distance 0 (for calibrating the estimate on the wells)."""
    u = _loo_errors()
    e, n = np.atleast_1d(np.asarray(e, float)), np.atleast_1d(np.asarray(n, float))
    d, j = u["tree"].query(np.c_[e, n], k=k + int(exclude_self))
    if exclude_self:
        d, j = d[:, 1:], j[:, 1:]
    w = np.where(d < max_km * 1000, 1 / np.maximum(d, 50) ** p, 0)
    has = w.sum(1) > 0
    rms = np.sqrt((w * u["err"][j] ** 2).sum(1) / np.maximum(w.sum(1), 1e-12))
    # shrink towards the national spread when the neighbours are few / far (effective sample size)
    n_eff = np.where(has, w.sum(1) ** 2 / np.maximum((w ** 2).sum(1), 1e-30), 0)
    g = 1.4826 * u["global_err"]                 # national robust SD
    err = np.where(has, (n_eff * rms + 2 * g) / (n_eff + 2), g)
    near = d[:, 0] / 1000
    flag = np.where(near > NO_WELL_KM, "no_wells_nearby", np.where(err > LARGE_ERR_M, "large_local_error", "ok"))
    return {"err_m": err, "nearest_km": near, "flag": flag}


def wtd_uncertainty_check() -> dict:
    """Calibration of wtd_uncertainty on the wells themselves (each well's own LOO error vs the local
    error from its neighbours): share of wells inside +-1 local error (target ~68 %) and the same
    for the constant national +-2.1 m band; shallow (< 2 m) wells reported separately."""
    u = _loo_errors()
    loc = wtd_uncertainty(u["xy"][:, 0], u["xy"][:, 1], exclude_self=True)["err_m"]
    a = np.abs(u["err"])
    sh = u["obs"] < 2.0
    cov = lambda m, band: round(100 * float(np.mean(a[m] <= band[m] if np.ndim(band) else a[m] <= band)), 1)
    allm = np.ones(len(a), bool)
    return {"n_wells": int(len(a)), "national_median_abs_err_m": round(u["global_err"], 2),
            "coverage_local_band_%": cov(allm, loc), "coverage_national_2.1m_%": cov(allm, 2.1),
            "shallow_lt_2m": {"n": int(sh.sum()), "median_abs_err_m": round(float(np.median(a[sh])), 2),
                              "median_bias_m (model - obs)": round(float(np.median(u["err"][sh])), 2),
                              "coverage_local_band_%": cov(sh, loc), "coverage_national_2.1m_%": cov(sh, 2.1)},
            "local_error_m_quantiles": {q: round(float(np.quantile(loc, q)), 2) for q in (0.1, 0.5, 0.9)}}
