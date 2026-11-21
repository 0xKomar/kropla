"""IMGW precipitation-station network (~1,000-2,000 rain gauges) for local daily rain.

Data: danepubliczne.imgw.pl .../dobowe/opad/{year}/{year}_{MM}_o.zip -> o_d_MM_YYYY.csv
(cp1250; code, name, year, month, day, precipitation sum [mm], status, ...). A file lists only days
with a record: a gauge that reports in a month but has no row for a day had no precipitation (0 mm);
status '8' = measurement missing.
Gauge positions are not published in wykaz_stacji.csv; the 9-digit code holds only the 1x1 degree
square (2 LL MM xxx: latitude LL, longitude MM). Positions come from the GeoNames dump for Poland
(CC BY 4.0, download.geonames.org), matching the gauge name to a populated place inside its square;
ambiguous or unmatched names are dropped. One bulk download, no per-name geocoding requests.
"""
from __future__ import annotations

import io
import unicodedata
import zipfile
from functools import lru_cache

import numpy as np
import pandas as pd

from . import sources

URL = "https://danepubliczne.imgw.pl/data/dane_pomiarowo_obserwacyjne/dane_meteorologiczne/dobowe/opad/{y}/{y}_{m:02d}_o.zip"
GEONAMES = "https://download.geonames.org/export/dump/PL.zip"
RAW = sources.ROOT / "data" / "raw" / "raingauges"
RAW.mkdir(parents=True, exist_ok=True)


def month(year: int, m: int) -> pd.DataFrame:
    raw = sources.cached_get(URL.format(y=year, m=m), binary=True, min_interval=0.3)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        df = pd.read_csv(z.open(name), header=None, encoding="cp1250", usecols=[0, 1, 2, 3, 4, 5, 6],
                         dtype={0: str, 1: str, 6: str})
    df.columns = ["code", "name", "y", "m", "d", "p", "status"]
    df["date"] = pd.to_datetime(dict(year=df.y, month=df.m, day=df.d), errors="coerce")
    df["p"] = pd.to_numeric(df.p.astype(str).str.replace(",", "."), errors="coerce")
    df.loc[df.status.fillna("").str.strip() == "8", "p"] = np.nan
    return df[["code", "name", "date", "p"]].dropna(subset=["date"])


def daily(years) -> pd.DataFrame:
    """Daily precipitation [mm], columns = gauge codes, index = dates (NaN = gauge not reporting)."""
    f = RAW / f"daily_{min(years)}_{max(years)}.pkl"
    if f.exists():
        return pd.read_pickle(f).apply(pd.to_numeric, errors="coerce")
    parts, names = [], {}
    for y in years:
        for m in range(1, 13):
            try:
                d = month(y, m)
            except Exception as e:                        # future months / missing files
                print(f"  ! rain gauges {y}-{m:02d}: {str(e)[:60]}")
                continue
            days = pd.date_range(pd.Timestamp(y, m, 1), periods=pd.Timestamp(y, m, 1).days_in_month)
            wide = d.pivot_table(index="date", columns="code", values="p", aggfunc="first").reindex(days)
            reporting = d.code.unique()
            names.update(dict(zip(d.code.astype(str), d.name)))
            wide = wide.reindex(columns=reporting)
            # reporting gauge without a row that day: no precipitation; explicit NaN (status 8) stays NaN
            listed = d.pivot_table(index="date", columns="code", values="p", aggfunc="size").reindex(days).reindex(
                columns=reporting).notna()
            wide = wide.where(listed, 0.0)
            parts.append(wide)
    out = pd.concat(parts).sort_index()
    out.columns = out.columns.astype(str)
    out.to_pickle(f)
    pd.Series(names, name="name").rename_axis("code").reset_index().to_csv(RAW / "gauge_names.csv", index=False)
    return out


def names() -> pd.DataFrame:
    return pd.read_csv(RAW / "gauge_names.csv", dtype={"code": str})


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").replace("ł", "l").replace("Ł", "L"))
    return "".join(c for c in s if not unicodedata.combining(c)).upper().strip()


@lru_cache(1)
def geonames_pl() -> pd.DataFrame:
    f = RAW / "geonames_PL.txt"
    if not f.exists():
        raw = sources.cached_get(GEONAMES, binary=True, min_interval=1.0)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            f.write_bytes(z.read("PL.txt"))
    g = pd.read_csv(f, sep="\t", header=None, usecols=[1, 2, 4, 5, 6, 14], quoting=3,
                    names=["name", "ascii", "lat", "lon", "fclass", "pop"], dtype={"name": str})
    g = g[g.fclass == "P"].copy()
    g["key"] = g.name.map(_norm)
    return g


def gauge_positions(codes_names: pd.DataFrame) -> pd.DataFrame:
    """codes_names: code, name -> code, name, lat, lon (only unambiguous matches in the code's square)."""
    g = geonames_pl()
    rows = []
    for code, name in codes_names[["code", "name"]].drop_duplicates("code").itertuples(index=False):
        c = str(code)
        if len(c) != 9 or not c.startswith("2"):
            continue
        la0, lo0 = int(c[1:3]), int(c[3:5])
        box = g[(g.lat >= la0) & (g.lat < la0 + 1) & (g.lon >= lo0) & (g.lon < lo0 + 1)]
        for cand in (name, str(name).split("-")[0], str(name).split(" ")[0]):
            hit = box[box.key == _norm(cand)]
            if len(hit) == 1 or (len(hit) > 1 and (hit[["lat", "lon"]].std().max() < 0.03)):
                rows.append({"code": c, "name": name, "lat": float(hit.lat.mean()), "lon": float(hit.lon.mean())})
                break
    return pd.DataFrame(rows)


def km(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(a))


def idw_rain(D: pd.DataFrame, pos: pd.DataFrame, lat: float, lon: float, k: int = 4, max_km: float = 25.0,
             exclude: str | None = None) -> pd.Series:
    """Daily rain at a point: inverse-distance mean of the k nearest REPORTING gauges within max_km."""
    p = pos[pos.code != exclude] if exclude else pos
    d = km(lat, lon, p.lat.to_numpy(), p.lon.to_numpy())
    near = p.assign(km=d)[d <= max_km].sort_values("km").head(3 * k)
    if near.empty:
        return pd.Series(np.nan, index=D.index)
    sub = D.reindex(columns=near.code)
    w = 1 / np.maximum(near.km.to_numpy(), 0.5) ** 2
    vals = sub.to_numpy(float)
    ok = np.isfinite(vals)
    # keep only the k nearest reporting gauges per day
    rank = np.cumsum(ok, axis=1)
    use = ok & (rank <= k)
    num = np.where(use, vals * w, 0).sum(1)
    den = np.where(use, w, 0).sum(1)
    return pd.Series(np.where(den > 0, num / np.maximum(den, 1e-12), np.nan), index=D.index)
