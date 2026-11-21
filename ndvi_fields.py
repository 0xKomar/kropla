"""Field-level yield proxy test: Sentinel-2 NDVI of declared winter-wheat fields vs
soil water capacity and modelled (Penman-Monteith) water deficit, 2020-2025.

    uv run --no-sync python ndvi_fields.py --commune 260305_3

Fields: ARiMR GSA declarations (crop = winter wheat), clipped to the gmina.
NDVI: Sentinel-2 L2A from Microsoft Planetary Computer (Azure West Europe, anonymous SAS),
      mean over clear observations 15 May - 25 Jun (heading - grain filling); clouds/shadows
      removed with the scene classification layer (keep SCL 4 vegetation, 5 bare soil).
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from shapely.geometry import shape

from dzialki import crops, model, soilhydro, sources, swapweather
from dzialki.stations import nearest

OUT = Path("data/ndvi")
PC_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
PC_SAS = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
WINDOW = ("05-15", "06-25")
_tok = {"t": None, "exp": 0}


def sas():
    if time.time() > _tok["exp"]:
        _tok["t"] = requests.get(PC_SAS, timeout=60).json()["token"]
        _tok["exp"] = time.time() + 40 * 60
    return _tok["t"]


def scenes(bbox_wgs, year, max_cloud=50):
    body = {"collections": ["sentinel-2-l2a"], "bbox": list(bbox_wgs),
            "datetime": f"{year}-{WINDOW[0]}/{year}-{WINDOW[1]}",
            "query": {"eo:cloud_cover": {"lt": max_cloud}}, "limit": 100}
    key = OUT / "stac" / f"{year}_{'_'.join(f'{v:.3f}' for v in bbox_wgs)}.json"
    if key.exists():
        feats = json.loads(key.read_text())
    else:
        feats = requests.post(PC_STAC, json=body, timeout=120).json()["features"]
        key.parent.mkdir(parents=True, exist_ok=True)
        key.write_text(json.dumps(feats))
    # one acquisition per date+tile
    seen, out = set(), []
    for f in sorted(feats, key=lambda f: f["properties"]["eo:cloud_cover"]):
        k = (f["properties"]["datetime"][:10], f["properties"].get("s2:mgrs_tile"))
        if k not in seen:
            seen.add(k); out.append(f)
    return out


def read_window(href, bounds_2180, cache: Path):
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds
    if cache.exists():
        with rasterio.open(cache) as s:
            return s.read(1), s.transform, s.crs
    env = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="YES",
               GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES", GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="3")
    with rasterio.Env(**env), rasterio.open(f"/vsicurl/{href}?{sas()}") as s:
        b = transform_bounds("EPSG:2180", s.crs, *bounds_2180)
        win = from_bounds(*b, s.transform).round_offsets().round_lengths()
        a = s.read(1, window=win)
        tr = s.window_transform(win)
        cache.parent.mkdir(parents=True, exist_ok=True)
        prof = dict(driver="GTiff", height=a.shape[0], width=a.shape[1], count=1, dtype=a.dtype,
                    crs=s.crs, transform=tr, compress="deflate")
        with rasterio.open(cache, "w", **prof) as d:
            d.write(a, 1)
    return a, tr, s.crs


def field_ndvi(fields: pd.DataFrame, feat, bounds_2180) -> pd.Series:
    """Mean NDVI per field for one scene (NaN where < 70 % of the field is clear)."""
    import rasterio.features
    from rasterio.warp import transform_geom
    sid = feat["id"]
    hrefs = {b: feat["assets"][b]["href"] for b in ("B04", "B08", "SCL")}
    with ThreadPoolExecutor(3) as ex:
        res = dict(zip(hrefs, ex.map(lambda b: read_window(hrefs[b], bounds_2180,
                                                           OUT / "s2" / sid / f"{b}.tif"), hrefs)))
    red, tr, crs = res["B04"]; nir = res["B08"][0]
    scl = res["SCL"][0]
    scl = np.kron(scl, np.ones((2, 2), scl.dtype))[:red.shape[0], :red.shape[1]]  # 20 m -> 10 m
    if scl.shape != red.shape:
        scl = np.pad(scl, ((0, red.shape[0] - scl.shape[0]), (0, red.shape[1] - scl.shape[1])), mode="edge")
    red = red.astype(float); nir = nir.astype(float)
    ndvi = (nir - red) / np.maximum(nir + red, 1)
    clear = np.isin(scl, [4, 5]) & (red > 0)
    shapes = [(transform_geom("EPSG:2180", crs, g.__geo_interface__), i + 1)
              for i, g in enumerate(fields.geometry)]
    lab = rasterio.features.rasterize(shapes, out_shape=red.shape, transform=tr, fill=0, dtype="int32",
                                      all_touched=False)
    n = len(fields)
    tot = np.bincount(lab.ravel(), minlength=n + 1)[1:]
    ok = np.bincount(lab.ravel(), weights=clear.ravel(), minlength=n + 1)[1:]
    s = np.bincount(lab.ravel(), weights=np.where(clear, ndvi, 0).ravel(), minlength=n + 1)[1:]
    mean = np.where((tot > 0) & (ok / np.maximum(tot, 1) >= 0.7), s / np.maximum(ok, 1), np.nan)
    return pd.Series(mean, index=fields.index)


def wheat_fields(year, commune, woj="26", min_ha=0.3) -> pd.DataFrame:
    if year in crops.GSA_WFS_YEARS:
        feats = crops.gsa_features_wfs(year, [commune])
    else:
        feats = crops.gsa_features_shapefile(year, woj, [commune])
    rows = []
    for f in feats:
        p = {k.lower(): v for k, v in f["properties"].items()}
        code = crops.classify_crop(p.get("roslina"), p.get("grupa_roslin") or p.get("gr_upraw"))
        if code != "winter_wheat":
            continue
        g = shape(f["geometry"])
        if not g.is_valid:
            g = g.buffer(0)
        g = g.intersection(commune)
        if g.area / 1e4 >= min_ha:
            rows.append({"year": year, "fid": str(f.get("id")), "area_ha": g.area / 1e4, "geometry": g})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--commune", default="260305_3")
    ap.add_argument("--years", default="2020-2025")
    ap.add_argument("--max-fields", type=int, default=600)
    a = ap.parse_args()
    y0, y1 = map(int, a.years.split("-"))
    OUT.mkdir(parents=True, exist_ok=True)
    commune, _ = sources.commune_geometry(a.commune)
    from pyproj import Transformer
    to_wgs = Transformer.from_crs(2180, 4326, always_xy=True)
    cx, cy = commune.centroid.coords[0]
    clon, clat = to_wgs.transform(cx, cy)
    b = commune.bounds
    lon0, lat0 = to_wgs.transform(b[0], b[1]); lon1, lat1 = to_wgs.transform(b[2], b[3])
    bbox_wgs = (lon0, lat0, lon1, lat1)
    st_w = nearest(clat, clon, 3)

    rows = []
    for yr in range(y0, y1 + 1):
        t0 = time.time()
        f = wheat_fields(yr, commune)
        if len(f) > a.max_fields:
            f = f.sample(a.max_fields, random_state=1)
        f = f.reset_index(drop=True)
        # soil water per field
        pts = [to_wgs.transform(*g.representative_point().coords[0]) for g in f.geometry]
        prof = soilhydro.profiles_for_points([p[0] for p in pts], [p[1] for p in pts], pad=0.01)
        f["awc_mm"] = prof[prof.bot_cm <= 100].groupby("pt").awc_mm.sum(min_count=5).reindex(range(len(f))).values
        # weather & PM deficit per field (same weather, field AWC)
        m = swapweather.weather_for_swap(st_w, [yr], clat, measured=True)
        w = pd.DataFrame({"tmax": m.TMAX, "tmin": m.TMIN, "precip": m.RAIN, "rs_mj": m.RAD / 1000,
                          "ea_kpa": m.HUM, "wind": m.WIND})
        sw = model.season_weather(w, yr, clat, "pm")
        f["deficit_mm"] = [model.water_balance(sw, t)["deficit_mm"] if t == t else np.nan for t in f.awc_mm]
        # NDVI
        sc = scenes(bbox_wgs, yr)
        vals = []
        for k, feat in enumerate(sc, 1):
            try:
                vals.append(field_ndvi(f, feat, commune.bounds))
            except Exception as e:
                print(f"    ! scene {feat['id']}: {e}")
            print(f"  {yr}: scene {k}/{len(sc)} {feat['properties']['datetime'][:10]}", flush=True)
        V = pd.concat(vals, axis=1) if vals else pd.DataFrame(index=f.index)
        f["ndvi_mean"] = V.mean(axis=1)
        f["ndvi_max"] = V.max(axis=1)
        f["n_clear_scenes"] = V.notna().sum(axis=1)
        f["season_deficit_gmina_mm"] = model.water_balance(sw, float(f.awc_mm.median()))["deficit_mm"]
        rows.append(f.drop(columns="geometry"))
        print(f"{yr}: {len(f)} wheat fields, {len(sc)} scenes, "
              f"{(f.n_clear_scenes > 0).mean():.0%} fields with NDVI, {time.time()-t0:.0f} s", flush=True)
        pd.concat(rows).round(4).to_csv(OUT / "fields_ndvi.csv", index=False)
    analyse(pd.concat(rows))


def analyse(df):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    df = df[df.n_clear_scenes > 0].copy()
    gus = sources.bdl_values("052610000000", 4332)
    per_year = []
    for yr, d in df.groupby("year"):
        per_year.append({"year": yr, "fields": len(d),
                         "ndvi_mean": d.ndvi_mean.mean(),
                         "deficit_mm": d.season_deficit_gmina_mm.iloc[0],
                         "gus_region_yield": gus.get(yr),
                         "rho_ndvi_awc": d.ndvi_mean.corr(d.awc_mm, method="spearman"),
                         "rho_ndvi_deficit": d.ndvi_mean.corr(d.deficit_mm, method="spearman")})
    P = pd.DataFrame(per_year)
    res = {"per_year": P.round(3).to_dict("records"),
           "between_years_r_ndvi_vs_deficit": round(P.ndvi_mean.corr(P.deficit_mm), 2),
           "between_years_r_ndvi_vs_gus_yield": round(P.ndvi_mean.corr(P.gus_region_yield), 2)}
    (OUT / "summary.json").write_text(json.dumps(res, indent=2, default=float))
    print(json.dumps(res, indent=1, default=float))

    fig, ax = plt.subplots(1, 3, figsize=(16, 5))
    for yr, d in df.groupby("year"):
        ax[0].scatter(d.awc_mm, d.ndvi_mean, s=6, alpha=0.5, label=str(yr))
    ax[0].set_xlabel("plant-available water 0-100 cm [mm] (SoilGrids+Rosetta)")
    ax[0].set_ylabel("NDVI, mean 15 May-25 Jun")
    ax[0].legend(fontsize=7, markerscale=2); ax[0].set_title("Within years: soil water vs greenness", loc="left")
    ax[1].bar(P.year.astype(str), P.rho_ndvi_awc, color="#4C78A8", label="ρ(NDVI, AWC)")
    ax[1].bar(P.year.astype(str), P.rho_ndvi_deficit, color="#F58518", alpha=0.6, width=0.4, label="ρ(NDVI, deficit)")
    ax[1].axhline(0, color="k", lw=0.6); ax[1].legend(fontsize=8)
    ax[1].set_title("Across-field Spearman correlation per year", loc="left")
    a2 = ax[2]; a2.plot(P.year, P.ndvi_mean, "o-", color="#54A24B", label="mean NDVI (wheat fields)")
    a2.set_ylabel("NDVI"); b2 = a2.twinx()
    b2.bar(P.year, P.deficit_mm, alpha=0.3, color="#F58518", label="PM water deficit [mm]")
    b2.plot(P.year, P.gus_region_yield, "s--", color="#B279A2", label="GUS region yield [dt/ha]")
    h1, l1 = a2.get_legend_handles_labels(); h2, l2 = b2.get_legend_handles_labels()
    a2.legend(h1 + h2, l1 + l2, fontsize=7, loc="lower left")
    a2.set_title("Between years", loc="left")
    fig.tight_layout(); fig.savefig(OUT / "ndvi_fields.png", dpi=120)


if __name__ == "__main__":
    main()
