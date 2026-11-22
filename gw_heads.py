"""Water-table depth from water-table ELEVATION (hydraulic head) + precise ground elevation.

    uv run --no-sync python gw_heads.py

Idea: the water table is a damped copy of the topography, so its elevation (m a.s.l.)
interpolates far better between wells than depth does. Then
    depth(point) = ground elevation (GUGiK 1 m LiDAR NMT, PL-EVRF2007) - head(point)
Geodesy: well ground levels (RZEDNA_TERENU) are often in Kronsztadt-86; NMT is PL-EVRF2007
(EVRF ≈ Kron86 + 0.15-0.17 m in Poland). We re-reference every well to NMT by sampling
the NMT at the well, which also exposes mislocated wells (|ΔH| large) - those are dropped.

Models compared with leave-one-well-out:
  F  Fan et al. 1 km equilibrium depth (as is)
  H1 head = a + b·z (one regression for Poland)          -> depth = z - head
  H2 H1 + inverse-distance interpolation of the neighbours' residuals (k=8)
  H3 H2 with z - Fan depth as an extra covariate (Fan head re-anchored to the LiDAR z)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from pyproj import Transformer
from scipy.spatial import cKDTree

from dzialki import groundwater as gw, sources

OUT = Path("data/groundwater"); OUT.mkdir(parents=True, exist_ok=True)
NMT_PT = "https://services.gugik.gov.pl/nmt/"
TO_WGS = Transformer.from_crs(2180, 4326, always_xy=True)


# axis-order benchmark (code review #8): EPSG:2180 easting/northing -> known ground heights
NMT_BENCHMARKS = [((357000.0, 505000.0), 81.7, "Poznań"), ((640000.0, 315000.0), 252.8, "Skalbmierz area")]


def check_axis_order(tol=2.0):
    """Assert the NMT service is queried with the right axis order (heights of known points)."""
    e = np.array([b[0][0] for b in NMT_BENCHMARKS]); n = np.array([b[0][1] for b in NMT_BENCHMARKS])
    z = nmt_heights(e, n)
    for (pt, ref, name), got in zip(NMT_BENCHMARKS, z):
        assert abs(got - ref) < tol, f"NMT axis-order check failed at {name}: {got} vs {ref}"
    return z


WCS_URL = "https://mapy.geoportal.gov.pl/wss/service/PZGIK/NMT/GRID1/WCS/DigitalTerrainModel"
WCS_CACHE = Path("data/cache/nmt_wcs")
_POINT_SERVICE_DOWN = False


def _wcs_tile(x0: int, y0: int, size: int, cell: int):
    """One NMT tile (AAIGRID, PL-EVRF2007-NH) from the GUGiK WCS, cached on disk; None on failure."""
    import hashlib, subprocess
    WCS_CACHE.mkdir(parents=True, exist_ok=True)
    f = WCS_CACHE / f"{x0}_{y0}_{size}_{cell}.asc"
    if not f.exists():
        q = (f"{WCS_URL}?SERVICE=WCS&VERSION=1.0.0&REQUEST=GetCoverage&COVERAGE=DTM_PL-EVRF2007-NH"
             f"&CRS=EPSG:2180&RESPONSE_CRS=EPSG:2180&FORMAT=AAIGRID&BBOX={x0},{y0},{x0 + size},{y0 + size}"
             f"&WIDTH={size // cell}&HEIGHT={size // cell}")
        for _ in range(3):
            try:
                raw = subprocess.run(["curl", "--silent", "--fail", "--max-time", "90", q],
                                     capture_output=True, timeout=95, check=True).stdout
            except (OSError, subprocess.SubprocessError):
                continue
            if raw.lstrip().startswith(b"ncols"):
                f.write_bytes(raw)
                break
        else:
            return None
    lines = f.read_text().splitlines()
    hdr = {}
    i = 0
    while lines[i].split()[0].lower() in ("ncols", "nrows", "xllcorner", "yllcorner", "xllcenter",
                                          "yllcenter", "cellsize", "nodata_value"):
        k, v = lines[i].split()[:2]; hdr[k.lower()] = float(v); i += 1
    z = np.array(" ".join(lines[i:]).split(), float).reshape(int(hdr["nrows"]), int(hdr["ncols"]))
    z[z == hdr.get("nodata_value", -9999)] = np.nan
    xll = hdr.get("xllcorner", hdr.get("xllcenter", 0) - hdr["cellsize"] / 2)
    yll = hdr.get("yllcorner", hdr.get("yllcenter", 0) - hdr["cellsize"] / 2)
    return z, xll, yll, hdr["cellsize"]


def wcs_heights(e, n, tile=4000, cell=10):
    """NMT heights at EPSG:2180 points (e = easting, n = northing) from WCS tiles: the fallback
    when the GUGiK point service is blocked (it redirects to integracja01.gugik.gov.pl/resp/nmt.php)."""
    e, n = np.asarray(e, float), np.asarray(n, float)
    out = np.full(len(e), np.nan)
    keys = np.c_[np.floor(e / tile), np.floor(n / tile)].astype(int)
    for kx, ky in {tuple(k) for k in keys[np.isfinite(e) & np.isfinite(n)]}:
        t = _wcs_tile(kx * tile, ky * tile, tile, cell)
        if t is None:
            continue
        z, xll, yll, cs = t
        sel = (keys[:, 0] == kx) & (keys[:, 1] == ky)
        col = np.clip(((e[sel] - xll) / cs).astype(int), 0, z.shape[1] - 1)
        row = np.clip((z.shape[0] - 1 - ((n[sel] - yll) / cs)).astype(int), 0, z.shape[0] - 1)
        out[sel] = z[row, col]
    return out


def nmt_heights(e, n, batch=150):
    """GUGiK NMT heights (PL-EVRF2007) for EPSG:2180 points; x=northing, y=easting order.
    Falls back to WCS tiles (wcs_heights) when the point service is blocked or returns nothing."""
    global _POINT_SERVICE_DOWN
    if _POINT_SERVICE_DOWN:
        return wcs_heights(e, n)
    try:
        out = _point_heights(e, n, batch)
    except Exception:
        out = np.full(len(e), np.nan)
    if len(out) and np.isnan(out).all():
        _POINT_SERVICE_DOWN = True
        print("  NMT point service unavailable -> WCS tiles", flush=True)
        return wcs_heights(e, n)
    return out


def _point_heights(e, n, batch=150):
    out = np.full(len(e), np.nan)
    for i in range(0, len(e), batch):
        lst = ",".join(f"{nn:.1f} {ee:.1f}" for ee, nn in zip(e[i:i + batch], n[i:i + batch]))
        n_pts = len(e[i:i + batch])
        ok = lambda raw, n_pts=n_pts: len([x for x in raw.decode("utf-8", "replace").strip().split(",")
                                           if len(x.split()) == 3]) == n_pts
        txt = sources.cached_get(NMT_PT, {"request": "GetHByPointList", "list": lst}, min_interval=0.3,
                                 validate=ok, retries=5)
        for k, item in enumerate(txt.strip().split(",")):
            parts = item.split()
            if len(parts) == 3:
                try:
                    out[i + k] = float(parts[2])
                except ValueError:
                    pass
    return out


def wells():
    m = gw.mwp_wells()
    m["obs"] = m.GLEBOKOSC_ZWIERCIADLA.where(m.GLEBOKOSC_ZWIERCIADLA.notna(), m.ZWIERCIADLO_SWOBODNE)
    u = m[(m.CHARAKTER_PUNKTU == "Zwierciadło swobodne") & (m.GLEBOKOSC_W_OD.fillna(0) < 30)
          & (m.obs >= 0) & (m.obs < 60)].copy()
    u["e"], u["n"] = u.WSP_X_1992.astype(float), u.WSP_Y_1992.astype(float)   # X = easting in this layer
    u = u[(u.e > 140000) & (u.e < 880000) & (u.n > 120000) & (u.n < 800000)]
    u["lon"], u["lat"] = TO_WGS.transform(u.e.values, u.n.values)
    u["z_nmt"] = nmt_heights(u.e.values, u.n.values)
    u["dz_well_minus_nmt"] = u.RZEDNA_TERENU - u.z_nmt
    u["fan"] = gw.wtd_at(u.lon.values, u.lat.values)
    u = u.reset_index(drop=True)
    # local relief ("topographic position"): point height minus mean height on rings around it
    for r in (250, 750):
        ang = np.radians(np.arange(0, 360, 45))
        E = (u.e.values[:, None] + r * np.sin(ang)).ravel(); N = (u.n.values[:, None] + r * np.cos(ang)).ravel()
        ring = nmt_heights(E, N).reshape(len(u), len(ang))
        u[f"tpi_{r}"] = u.z_nmt - np.nanmean(ring, axis=1)
    return u


def metrics(obs, pred):
    ok = np.isfinite(obs) & np.isfinite(pred)
    o, p = obs[ok], pred[ok]
    b = [0, 2, 5, 10, 1e9]
    co, cp = np.digitize(o, b) - 1, np.digitize(p, b) - 1
    return {"n": int(ok.sum()), "spearman": round(float(pd.Series(o).corr(pd.Series(p), method="spearman")), 2),
            "median_abs_err_m": round(float(np.median(np.abs(o - p))), 2),
            "rmse_m": round(float(np.sqrt(np.mean((o - p) ** 2))), 2),
            "class_exact_%": round(100 * float(np.mean(co == cp)), 0),
            "class_within1_%": round(100 * float(np.mean(np.abs(co - cp) <= 1)), 0),
            "shallow<2m_hit_rate_%": round(100 * float(np.mean(cp[co == 0] == 0)), 0) if (co == 0).any() else None}


def loo_head(u, cov_cols, k=8, p=2.0, max_km=60):
    """Leave-one-out: OLS head ~ covariates on the other wells + IDW of neighbour residuals."""
    X = np.c_[np.ones(len(u)), u[cov_cols].to_numpy(float)]
    y = u["head"].to_numpy(float)
    xy = u[["e", "n"]].to_numpy()
    tree = cKDTree(xy)
    pred_reg, pred_full = np.empty(len(u)), np.empty(len(u))
    # exact leave-one-out: the regression without well i (Sherman-Morrison), and the neighbours'
    # residuals recomputed from THAT regression (code review #8: in-sample residuals were optimistic)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    XtXi = np.linalg.pinv(X.T @ X)
    h = np.einsum("ij,jk,ik->i", X, XtXi, X)
    res = y - X @ beta
    loo_res = res / (1 - h)
    pred_reg = y - loo_res
    for i in range(len(u)):
        beta_i = beta - XtXi @ X[i] * loo_res[i]      # = beta fitted without well i
        d, j = tree.query(xy[i], k=k + 1)
        d, j = d[1:], j[1:]                          # drop self
        keep = d < max_km * 1000
        if keep.any():
            w = 1 / np.maximum(d[keep], 50) ** p
            r_nb = y[j[keep]] - X[j[keep]] @ beta_i
            pred_full[i] = pred_reg[i] + np.sum(w * r_nb) / w.sum()
        else:
            pred_full[i] = pred_reg[i]
    return pred_reg, pred_full, beta


def main():
    print("NMT axis-order benchmark:", check_axis_order())
    u = wells()
    # PIG-PIB layer: WSP_X_1992 is the easting. If the axes were swapped, the reported well ground
    # levels would disagree with the LiDAR heights by tens of metres, not decimetres.
    med_abs = float(u.dz_well_minus_nmt.abs().median())
    assert med_abs < 2.0, f"well coordinates look swapped: median |well level - NMT| = {med_abs:.1f} m"
    print(f"{len(u)} shallow unconfined wells; NMT height found for {u.z_nmt.notna().sum()}")
    dz = u.dz_well_minus_nmt.dropna()
    geo = {"median_well_minus_nmt_m": round(float(dz.median()), 2),
           "IQR_m": [round(float(dz.quantile(.25)), 2), round(float(dz.quantile(.75)), 2)],
           "share_|dz|>5m_%": round(100 * float((dz.abs() > 5).mean()), 1),
           "expected_Kron86_to_EVRF2007_m": "-0.15..-0.17 (well levels in Kron86 would read lower)"}
    print("geodesy check (well level - NMT):", geo)
    u = u[u.z_nmt.notna() & (u.dz_well_minus_nmt.abs() <= 5)].copy()      # drop mislocated wells
    u["head"] = u.z_nmt - u.obs                                            # water-table elevation, EVRF2007
    u["fan_head"] = u.z_nmt - u.fan
    res = {"geodesy": geo, "n_wells_used": len(u), "F_fan_as_is": metrics(u.obs.values, u.fan.values)}
    for name, cols in (("H_z", ["z_nmt"]), ("H_z_fan", ["z_nmt", "fan_head"]),
                       ("H_z_fan_tpi", ["z_nmt", "fan_head", "tpi_250", "tpi_750"])):
        reg, full, beta = loo_head(u, cols)
        res[f"{name}_regression_only"] = metrics(u.obs.values, (u.z_nmt - reg).clip(lower=0).values)
        res[f"{name}_plus_neighbour_residuals"] = metrics(u.obs.values, (u.z_nmt - full).clip(lower=0).values)
        res[f"{name}_coefficients"] = [round(float(b), 4) for b in beta]
        u[f"pred_{name}"] = (u.z_nmt - full).clip(lower=0)
    (OUT / "gw_heads_summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    u.to_csv(OUT / "wells_heads_loo.csv", index=False)
    print(json.dumps(res, indent=1, ensure_ascii=False))
    figure(u, res)


def figure(u, res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(16, 5))
    ax[0].hist(u.dz_well_minus_nmt, bins=np.arange(-5, 5.01, 0.25), color="#4C78A8")
    ax[0].axvline(-0.16, color="r", ls="--", label="Kron86 → EVRF2007 shift")
    ax[0].set_xlabel("well ground level − LiDAR NMT [m]"); ax[0].legend(fontsize=8)
    ax[0].set_title(f"Geodesy check: median {res['geodesy']['median_well_minus_nmt_m']} m", loc="left")
    for a, col, name in ((ax[1], "fan", "Fan 1 km map"), (ax[2], "pred_H_z_fan_tpi", "head model (LiDAR z, relief, Fan, wells)")):
        a.scatter(u.obs, u[col], s=6, alpha=0.5)
        a.plot([0, 30], [0, 30], "k--", lw=0.8); a.set_xlim(0, 30); a.set_ylim(0, 30)
        a.set_xlabel("measured depth to water [m]"); a.set_ylabel("predicted [m]")
        key = "F_fan_as_is" if col == "fan" else "H_z_fan_tpi_plus_neighbour_residuals"
        m = res[key]
        a.set_title(f"{name} (leave-one-out)\nSpearman {m['spearman']}, median |err| {m['median_abs_err_m']} m, "
                    f"class within-1 {m['class_within1_%']:.0f}%", loc="left", fontsize=9)
    fig.tight_layout(); fig.savefig(OUT / "gw_heads.png", dpi=120)


if __name__ == "__main__":
    main()
