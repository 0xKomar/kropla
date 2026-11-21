"""Pair IUNG soil-moisture station-years with winter-wheat yields from the nearest COBORU trial.

IUNG's stated aim is to relate "days below the wilting point" to yield; their yields are not
public, so the nearest COBORU variety-trial site (same year) stands in. COBORU yields are
high-input trial yields, not farm yields, and the pair can be tens of km apart: treat this as
a screening table, not calibration data.

Water-stress metrics per station/point/year (season 1 April - 31 July, root zone 10-60 cm):
  stress_days_pf4  - days with any 10-60 cm sample in pF class >= 4 (near/below wilting, pF 4.2)
  dry_days_pf3     - days with any 10-60 cm sample in pF class >= 3 (readily available water used up)
  storage_mid_mm   - mean 10-100 cm storage (moisture class midpoints), and its minimum

Output: data/poland_obs/iung_coboru_pairs.csv
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OBS = ROOT / "data" / "poland_obs"
MAX_KM = 60.0


def haversine_km(lat1, lon1, lat2, lon2):
    p = np.pi / 180
    a = (np.sin((lat2 - lat1) * p / 2) ** 2
         + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * np.arcsin(np.sqrt(a))


def main():
    d = pd.read_csv(OBS / "iung_adms" / "daily.csv.gz", parse_dates=["date"])
    d["year"] = d.date.dt.year
    season = d[(d.date.dt.month >= 4) & (d.date.dt.month <= 7)]
    pf = season[(season.indicator == "p") & season.depth_cm.between(10, 60)]
    # pF class index: 0 <=1, 1 1-2, 2 2-3, 3 3-4, 4 4-5, 5 5-6, 6 >6  -> pF floor = class
    day = pf.groupby(["station_id", "point", "year", "date"])["class"].max().reset_index()
    m = day.groupby(["station_id", "point", "year"]).agg(
        season_days=("date", "size"),
        stress_days_pf4=("class", lambda c: int((c >= 4).sum())),
        dry_days_pf3=("class", lambda c: int((c >= 3).sum()))).reset_index()

    st = pd.read_csv(OBS / "iung_adms" / "storage.csv", parse_dates=["date"])
    st["year"] = st.date.dt.year
    st = st[(st.date.dt.month >= 4) & (st.date.dt.month <= 7)]
    s = st.groupby(["station_id", "point", "year"]).agg(
        storage_mid_mm=("storage_mid_mm", "mean"), storage_min_mm=("storage_mid_mm", "min")
    ).reset_index()
    m = m.merge(s, on=["station_id", "point", "year"], how="outer")

    stations = pd.read_csv(OBS / "iung_stations.csv")
    m = m.merge(stations[["station_id", "station", "lat", "lon", "coord_confidence"]], on="station_id")

    cob = pd.read_csv(ROOT / "data" / "coboru" / "labelled_site_years.csv")
    cob = cob.dropna(subset=["lat", "lon", "yield_a1"])
    rows = []
    for _, r in m.iterrows():
        rec = r.to_dict()
        rec.update(coboru_site=None, coboru_km=np.nan, yield_a1=np.nan, yield_a2=np.nan,
                   coboru_kompleks=None)
        if pd.notna(r.lat):
            c = cob[cob.year == r.year].copy()
            if len(c):
                c["km"] = haversine_km(r.lat, r.lon, c.lat.values, c.lon.values)
                best = c.nsmallest(1, "km").iloc[0]
                if best.km <= MAX_KM:
                    rec.update(coboru_site=best.site, coboru_km=round(best.km, 1),
                               yield_a1=best.yield_a1, yield_a2=best.yield_a2,
                               coboru_kompleks=best.kompleks)
        rows.append(rec)
    out = pd.DataFrame(rows).sort_values(["station_id", "point", "year"])
    out.to_csv(OBS / "iung_coboru_pairs.csv", index=False)
    paired = out.dropna(subset=["yield_a1"])
    print(f"{len(out)} station-point-years, {len(paired)} paired with COBORU <= {MAX_KM:.0f} km "
          f"({paired.station_id.nunique()} stations)")
    if len(paired) > 5:
        # one value per station-year (mean over points) to avoid pseudo-replication
        sy = paired.groupby(["station_id", "year"]).agg(
            stress=("stress_days_pf4", "mean"), dry=("dry_days_pf3", "mean"),
            storage=("storage_mid_mm", "mean"), y=("yield_a1", "first")).dropna()
        for k in ("stress", "dry", "storage"):
            print(f"  Spearman r(yield_a1, {k}) = {sy[k].corr(sy.y, method='spearman'):+.2f} "
                  f"(n={len(sy)} station-years)")


if __name__ == "__main__":
    main()
